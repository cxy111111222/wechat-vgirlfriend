"""微信 4.x SQLCipher 4 数据库解密（AES-256-CBC + HMAC-SHA512）。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import hashlib
import hmac as hmac_mod
import os
import re
import struct
import subprocess

from Crypto.Cipher import AES

PAGE_SZ = 4096
KEY_SZ = 32
SALT_SZ = 16
RESERVE_SZ = 80
HMAC_SZ = 64
SQLITE_HDR = b"SQLite format 3\x00"

kernel32 = ctypes.windll.kernel32
MEM_COMMIT = 0x1000
READABLE = {0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80}


class MBI(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_uint64),
        ("AllocationBase", ctypes.c_uint64),
        ("AllocationProtect", wt.DWORD),
        ("_pad1", wt.DWORD),
        ("RegionSize", ctypes.c_uint64),
        ("State", wt.DWORD),
        ("Protect", wt.DWORD),
        ("Type", wt.DWORD),
        ("_pad2", wt.DWORD),
    ]


def derive_mac_key(enc_key: bytes, salt: bytes) -> bytes:
    mac_salt = bytes(b ^ 0x3A for b in salt)
    return hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, dklen=KEY_SZ)


def verify_key_for_db(enc_key: bytes, page1: bytes) -> bool:
    salt = page1[:SALT_SZ]
    mac_key = derive_mac_key(enc_key, salt)
    p1_hmac_data = page1[SALT_SZ : PAGE_SZ - RESERVE_SZ + 16]
    p1_stored_hmac = page1[PAGE_SZ - HMAC_SZ : PAGE_SZ]
    hm = hmac_mod.new(mac_key, p1_hmac_data, hashlib.sha512)
    hm.update(struct.pack("<I", 1))
    return hm.digest() == p1_stored_hmac


def decrypt_page(enc_key: bytes, page_data: bytes, pgno: int) -> bytes:
    iv = page_data[PAGE_SZ - RESERVE_SZ : PAGE_SZ - RESERVE_SZ + 16]
    if pgno == 1:
        encrypted = page_data[SALT_SZ : PAGE_SZ - RESERVE_SZ]
        decrypted = AES.new(enc_key, AES.MODE_CBC, iv).decrypt(encrypted)
        return bytes(bytearray(SQLITE_HDR + decrypted + b"\x00" * RESERVE_SZ))
    encrypted = page_data[: PAGE_SZ - RESERVE_SZ]
    decrypted = AES.new(enc_key, AES.MODE_CBC, iv).decrypt(encrypted)
    return decrypted + b"\x00" * RESERVE_SZ


def decrypt_database(db_path: str, out_path: str, enc_key_hex: str) -> bool:
    enc_key = bytes.fromhex(enc_key_hex)
    total_pages = os.path.getsize(db_path) // PAGE_SZ
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(db_path, "rb") as fin, open(out_path, "wb") as fout:
        for pgno in range(1, total_pages + 1):
            page = fin.read(PAGE_SZ)
            if len(page) < PAGE_SZ:
                break
            fout.write(decrypt_page(enc_key, page, pgno))
    return os.path.getsize(out_path) > 0


def get_weixin_pid() -> int:
    r = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq Weixin.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
    )
    best = (0, 0)
    for line in r.stdout.strip().split("\n"):
        if not line.strip():
            continue
        parts = line.strip('"').split('","')
        if len(parts) >= 5:
            pid = int(parts[1])
            mem = int(parts[4].replace(",", "").replace(" K", "").strip() or "0")
            if mem > best[1]:
                best = (pid, mem)
    if not best[0]:
        raise RuntimeError("Weixin.exe 未运行，请先登录微信 PC 版")
    return best[0]


def _read_mem(h, addr: int, sz: int) -> bytes | None:
    buf = ctypes.create_string_buffer(sz)
    n = ctypes.c_size_t(0)
    if kernel32.ReadProcessMemory(h, ctypes.c_uint64(addr), buf, sz, ctypes.byref(n)):
        return buf.raw[: n.value]
    return None


def _enum_regions(h) -> list[tuple[int, int]]:
    regs = []
    addr = 0
    mbi = MBI()
    while addr < 0x7FFFFFFFFFFF:
        if kernel32.VirtualQueryEx(h, ctypes.c_uint64(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)) == 0:
            break
        if mbi.State == MEM_COMMIT and mbi.Protect in READABLE and mbi.RegionSize > 0:
            regs.append((mbi.BaseAddress, mbi.RegionSize))
        addr = mbi.BaseAddress + mbi.RegionSize
    return regs


def find_db_keys(db_dir: str) -> dict[str, dict]:
    """从 Weixin.exe 内存扫描密钥，返回 {相对路径: {enc_key, salt, path}}。"""
    db_files: list[tuple[str, str, str, bytes]] = []
    salt_to_dbs: dict[str, list[str]] = {}

    for root, _, files in os.walk(db_dir):
        for fname in files:
            if not fname.endswith(".db") or fname.endswith(("-wal", "-shm")):
                continue
            path = os.path.join(root, fname)
            if os.path.getsize(path) < PAGE_SZ:
                continue
            with open(path, "rb") as fh:
                page1 = fh.read(PAGE_SZ)
            salt = page1[:SALT_SZ].hex()
            rel = os.path.relpath(path, db_dir)
            db_files.append((rel, path, salt, page1))
            salt_to_dbs.setdefault(salt, []).append(rel)

    pid = get_weixin_pid()
    h = kernel32.OpenProcess(0x0010 | 0x0400, False, pid)
    if not h:
        raise RuntimeError("无法读取 Weixin.exe 进程内存，可尝试以管理员身份运行")

    key_map: dict[str, str] = {}
    hex_re = re.compile(rb"x'([0-9a-fA-F]{64,192})'")

    for base, size in _enum_regions(h):
        data = _read_mem(h, base, size)
        if not data:
            continue
        for m in hex_re.finditer(data):
            hex_str = m.group(1).decode()
            if len(hex_str) == 96:
                enc_key_hex, salt_hex = hex_str[:64], hex_str[64:]
            elif len(hex_str) == 64:
                enc_key_hex, salt_hex = hex_str, None
            elif len(hex_str) > 96:
                enc_key_hex, salt_hex = hex_str[:64], hex_str[-32:]
            else:
                continue

            enc_key = bytes.fromhex(enc_key_hex)
            if salt_hex and salt_hex in salt_to_dbs and salt_hex not in key_map:
                for _, _, s, page1 in db_files:
                    if s == salt_hex and verify_key_for_db(enc_key, page1):
                        key_map[salt_hex] = enc_key_hex
                        break
            elif salt_hex is None:
                for _, _, s, page1 in db_files:
                    if s not in key_map and verify_key_for_db(enc_key, page1):
                        key_map[s] = enc_key_hex

    kernel32.CloseHandle(h)

    result: dict[str, dict] = {}
    for rel, path, salt, _ in db_files:
        if salt in key_map:
            result[rel] = {"enc_key": key_map[salt], "salt": salt, "path": path}
    return result


def decrypt_all_databases(db_dir: str, keys: dict[str, dict], out_dir: str) -> None:
    for rel, info in keys.items():
        dst = os.path.join(out_dir, rel.replace(".db", ".decrypted.db"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        decrypt_database(info["path"], dst, info["enc_key"])
