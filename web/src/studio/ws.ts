export type StudioEvent =
  | { event: 'connection.ack'; payload: { active_conversation_id?: string; glb_url?: string } }
  | { event: 'message.new'; payload: Record<string, unknown> }
  | { event: 'performance.start'; payload: Record<string, unknown> }
  | { event: 'performance.end'; payload: { conversation_id: string; message_id: string } }
  | { event: 'avatar.reload'; payload: { conversation_id: string; glb_url: string } }
  | { event: 'conversation.updated'; payload: Record<string, unknown> }

export type StudioWsHandlers = {
  onAck?: (payload: StudioEvent extends { event: 'connection.ack' } ? StudioEvent['payload'] : never) => void
  onMessage?: (payload: Record<string, unknown>) => void
  onPerformanceStart?: (payload: Record<string, unknown>) => void
  onPerformanceEnd?: (payload: { conversation_id: string; message_id: string }) => void
  onAvatarReload?: (payload: { conversation_id: string; glb_url: string }) => void
  onConversationUpdated?: (payload: Record<string, unknown>) => void
}

const WS_BASE = import.meta.env.VITE_STUDIO_WS_URL || ''

function wsUrl(conversationId?: string) {
  const base = WS_BASE || `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/studio`
  if (conversationId) return `${base}?conversation_id=${encodeURIComponent(conversationId)}`
  return base
}

export class StudioWs {
  private ws: WebSocket | null = null
  private handlers: StudioWsHandlers = {}
  private reconnectTimer = 0

  connect(conversationId?: string, handlers: StudioWsHandlers = {}) {
    this.handlers = handlers
    this.ws?.close()
    this.ws = new WebSocket(wsUrl(conversationId))
    this.ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as StudioEvent
        this.dispatch(data)
      } catch {
        /* ignore */
      }
    }
    this.ws.onclose = () => {
      window.clearTimeout(this.reconnectTimer)
      this.reconnectTimer = window.setTimeout(() => this.connect(conversationId, this.handlers), 3000)
    }
  }

  private dispatch(data: StudioEvent) {
    switch (data.event) {
      case 'connection.ack':
        this.handlers.onAck?.(data.payload)
        break
      case 'message.new':
        this.handlers.onMessage?.(data.payload)
        break
      case 'performance.start':
        this.handlers.onPerformanceStart?.(data.payload)
        break
      case 'performance.end':
        this.handlers.onPerformanceEnd?.(data.payload)
        break
      case 'avatar.reload':
        this.handlers.onAvatarReload?.(data.payload)
        break
      case 'conversation.updated':
        this.handlers.onConversationUpdated?.(data.payload)
        break
    }
  }

  close() {
    window.clearTimeout(this.reconnectTimer)
    this.ws?.close()
    this.ws = null
  }
}
