from __future__ import annotations

from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table

from wechat_distill.config import AppConfig
from wechat_distill.deploy import deploy_skill_to_openclaw
from wechat_distill.eval import evaluate_human_likeness
from wechat_distill.extract import list_contacts, load_messages
from wechat_distill.pipeline import run_pipeline
from wechat_distill.process import filter_messages
from wechat_distill.runner import distill_contact, init_databases

app = typer.Typer(
    name="wechat-distill",
    help="将微信聊天记录蒸馏为 Cursor Agent Skills",
    add_completion=False,
)
console = Console()


def _cfg(config: Path | None) -> AppConfig:
    return AppConfig.load(config)


def _save_pywxdump_paths(cfg: AppConfig, paths: dict[str, str]) -> None:
    config_path = cfg.project_root / "config.yaml"
    example = cfg.project_root / "config.example.yaml"
    if config_path.exists():
        data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    elif example.exists():
        data = yaml.safe_load(example.read_text(encoding="utf-8")) or {}
    else:
        data = {}
    data.setdefault("wechat", {})
    data["wechat"]["merge_db_path"] = paths.get("merge_db_path", "")
    data["wechat"]["my_wxid"] = paths.get("my_wxid", "")
    config_path.write_text(
        yaml.dump(data, allow_unicode=True, default_flow_style=False),
        encoding="utf-8",
    )
    console.print(f"[green]已更新[/green] {config_path}")


@app.command("init")
def cmd_init(
    config: Path = typer.Option(None, "--config", "-c"),
    refresh: bool = typer.Option(False, "--refresh", "-r", help="强制重新解密"),
):
    """解密本地微信数据库（自动选择 4.x 或 3.x）。"""
    cfg = _cfg(config)
    console.print("[bold]正在初始化微信数据库…[/bold]")
    result = init_databases(cfg, refresh=refresh)
    if result.get("backend") == "pywxdump":
        _save_pywxdump_paths(cfg, result)
    for k, v in result.items():
        console.print(f"  {k}: {v}")


@app.command("list-contacts")
def cmd_list_contacts(
    config: Path = typer.Option(None, "--config", "-c"),
    keyword: str = typer.Option("", "--keyword", "-k", help="按昵称/备注筛选"),
    limit: int = typer.Option(50, "--limit", "-n"),
):
    """列出联系人。"""
    cfg = _cfg(config)
    rows = list_contacts(cfg)
    if keyword:
        kw = keyword.lower()
        rows = [
            r
            for r in rows
            if kw in (r.get("nickname") or "").lower()
            or kw in (r.get("remark") or "").lower()
            or kw in (r.get("wxid") or "").lower()
        ]
    table = Table(title="联系人")
    table.add_column("wxid", style="dim", max_width=28)
    table.add_column("昵称")
    table.add_column("备注")
    for r in rows[:limit]:
        table.add_row(r["wxid"], r.get("nickname", ""), r.get("remark", ""))
    console.print(table)
    if len(rows) > limit:
        console.print(f"[dim]共 {len(rows)} 人，仅显示前 {limit} 条[/dim]")


@app.command("preview")
def cmd_preview(
    config: Path = typer.Option(None, "--config", "-c"),
    contact: str = typer.Option(None, "--contact"),
    lines: int = typer.Option(30, "--lines", "-n"),
):
    """预览过滤后的聊天样本。"""
    cfg = _cfg(config)
    if contact:
        cfg.wechat.contact = contact
    if not cfg.wechat.contact:
        console.print("[red]请设置 --contact 或 config.yaml 中的 wechat.contact[/red]")
        raise typer.Exit(1)
    msgs = load_messages(cfg)
    filtered = filter_messages(msgs)
    console.print(f"原始 {len(msgs)} 条 → 过滤后 {len(filtered)} 条")
    for m in filtered[:lines]:
        console.print(m.format_line(their_label=cfg.wechat.contact))


@app.command("run")
def cmd_run(
    config: Path = typer.Option(None, "--config", "-c"),
    contact: str = typer.Option(None, "--contact", help="联系人昵称/备注/wxid"),
    input_file: Path = typer.Option(None, "--input", "-i", help="从 JSON/TXT 导入"),
    refresh: bool = typer.Option(False, "--refresh", "-r", help="重新解密数据库"),
    no_export: bool = typer.Option(False, "--no-export", help="不缓存 data/exports"),
    include_group: bool | None = typer.Option(
        None, "--include-group/--no-group", help="是否包含该联系人在群聊中的发言"
    ),
    include_private: bool | None = typer.Option(
        None, "--include-private/--no-private", help="是否包含私聊记录"
    ),
    deploy: bool = typer.Option(False, "--deploy", help="自动部署到 OpenClaw 当前技能目录"),
    deploy_skill_id: str = typer.Option(
        "weixin-human-chat",
        "--deploy-skill-id",
        help="部署目标技能 ID（通常替换 weixin-human-chat）",
    ),
    deploy_workspace: Path = typer.Option(
        None, "--deploy-workspace", help="OpenClaw workspace 路径，默认 ~/.openclaw/workspace"
    ),
    restart_gateway: bool = typer.Option(
        False, "--restart-gateway", help="部署后自动重启 OpenClaw Gateway"
    ),
):
    """执行完整蒸馏，输出到 .cursor/skills/。"""
    cfg = _cfg(config)
    if contact:
        cfg.wechat.contact = contact
    if include_group is not None:
        cfg.wechat.include_group = include_group
    if include_private is not None:
        cfg.wechat.include_private = include_private
    if input_file:
        if not cfg.wechat.contact:
            cfg.wechat.contact = "导入联系人"
        out = run_pipeline(cfg, source_file=input_file)
        _deploy_if_needed(
            out,
            deploy=deploy,
            deploy_skill_id=deploy_skill_id,
            deploy_workspace=deploy_workspace,
            restart_gateway=restart_gateway,
        )
        return
    if not cfg.wechat.contact:
        console.print("[red]请设置 --contact 或在 config.yaml 配置 wechat.contact[/red]")
        raise typer.Exit(1)
    out = distill_contact(cfg, cfg.wechat.contact, refresh_db=refresh, save_export=not no_export)
    _deploy_if_needed(
        out,
        deploy=deploy,
        deploy_skill_id=deploy_skill_id,
        deploy_workspace=deploy_workspace,
        restart_gateway=restart_gateway,
    )


@app.command("from-file")
def cmd_from_file(
    input_file: Path = typer.Argument(..., exists=True, help="JSON 或 TXT"),
    config: Path = typer.Option(None, "--config", "-c"),
    contact: str = typer.Option("导入联系人", "--contact"),
):
    """从导出文件蒸馏（不读取微信）。"""
    cfg = _cfg(config)
    cfg.wechat.contact = contact
    run_pipeline(cfg, source_file=input_file)


@app.command("eval")
def cmd_eval(
    config: Path = typer.Option(None, "--config", "-c"),
    input_file: Path = typer.Option(None, "--input", "-i", help="用 JSON/TXT 作为评测样本"),
    contact: str = typer.Option(None, "--contact", help="联系人（不传则用 config.yaml）"),
    skill_file: Path = typer.Option(None, "--skill", help="待评测 SKILL.md 路径"),
):
    """自动评测 skill 的“真人聊天拟真度”并给出改进建议。"""
    cfg = _cfg(config)
    if contact:
        cfg.wechat.contact = contact
    if not cfg.wechat.contact:
        console.print("[red]请设置 --contact 或在 config.yaml 配置 wechat.contact[/red]")
        raise typer.Exit(1)

    msgs = load_messages(cfg, source_path=input_file) if input_file else load_messages(cfg)
    msgs = filter_messages(msgs)
    if cfg.skill.focus == "me":
        msgs = [m for m in msgs if m.is_sender is True]
    elif cfg.skill.focus == "them":
        msgs = [m for m in msgs if m.is_sender is False]
    if not msgs:
        console.print("[red]评测样本为空（过滤后无消息）[/red]")
        raise typer.Exit(1)

    path = skill_file or cfg.skill_output_path()
    if not path.exists():
        console.print(f"[red]未找到 skill 文件: {path}[/red]")
        raise typer.Exit(1)
    text = path.read_text(encoding="utf-8")
    report = evaluate_human_likeness(msgs, text)

    table = Table(title="真人聊天拟真度评测")
    table.add_column("项")
    table.add_column("值")
    table.add_row("综合分", f"{report['score']}/100")
    metrics = report.get("metrics", {})
    table.add_row("样本条数", str(metrics.get("total_messages", 0)))
    table.add_row("中位字数", str(metrics.get("median_len", 0)))
    table.add_row("短句占比(<=20字)", f"{metrics.get('short_ratio_pct', 0)}%")
    table.add_row("表情占比", f"{metrics.get('emoji_ratio_pct', 0)}%")
    table.add_row("句尾问句占比", f"{metrics.get('question_ratio_pct', 0)}%")
    table.add_row("短语命中数", str(metrics.get("phrase_overlap_hits", 0)))
    console.print(table)

    checks = report.get("checks", {})
    for k, v in checks.items():
        console.print(f"[dim]- {k}: {'OK' if v else 'MISS'}[/dim]")

    console.print("[bold]优化建议[/bold]")
    for s in report.get("suggestions", []):
        console.print(f"- {s}")


def _deploy_if_needed(
    skill_path: Path,
    *,
    deploy: bool,
    deploy_skill_id: str,
    deploy_workspace: Path | None,
    restart_gateway: bool,
) -> None:
    if not deploy:
        return
    target, backup = deploy_skill_to_openclaw(
        skill_path,
        target_skill_id=deploy_skill_id,
        workspace_dir=deploy_workspace,
        restart_gateway=restart_gateway,
    )
    console.print(f"[green]已部署[/green] {target}")
    if backup:
        console.print(f"[dim]已备份旧版本: {backup}[/dim]")
    if restart_gateway:
        console.print("[dim]已尝试重启 OpenClaw Gateway[/dim]")


if __name__ == "__main__":
    app()
