import { useEffect, useRef } from 'react'
import { tokenStorage } from '../api/client'

function getWsBaseUrl() {
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'
  const url = new URL(apiBase)
  const protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${url.host}`
}

export function useWebSocket(path, onMessage, enabled = true) {
  const handlerRef = useRef(onMessage)

  useEffect(() => {
    handlerRef.current = onMessage
  }, [onMessage])

  useEffect(() => {
    if (!enabled || !path) return undefined
    const token = tokenStorage.getAccess()
    if (!token) return undefined

    const wsUrl = `${getWsBaseUrl()}${path}?token=${encodeURIComponent(token)}`
    const socket = new WebSocket(wsUrl)

    socket.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data)
        handlerRef.current?.(parsed)
      } catch {
        // Ignore non-JSON frames
      }
    }

    return () => {
      if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
        socket.close()
      }
    }
  }, [path, enabled])
}
