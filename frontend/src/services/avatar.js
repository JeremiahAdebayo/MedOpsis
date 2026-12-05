import { API_BASE_URL } from './api.js'

export class AvatarApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.name = 'AvatarApiError'
    this.status = status
  }
}

async function request(path, { method = 'POST', token, keepalive = false } = {}) {
  if (!token) {
    throw new AvatarApiError('Your session has expired. Please sign in again.', 401)
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        Accept: 'application/json',
        Authorization: `Bearer ${token}`,
      },
      keepalive,
    })
  } catch {
    throw new AvatarApiError(
      'Unable to reach MedOpsis. Check your connection and try again.',
    )
  }

  if (response.status === 204) return null

  let data
  try {
    data = await response.json()
  } catch {
    throw new AvatarApiError(
      'The server returned an unexpected response. Please try again.',
      response.status,
    )
  }

  if (!response.ok) {
    const message =
      typeof data?.detail === 'string'
        ? data.detail
        : response.status >= 500
          ? 'The avatar service is temporarily unavailable.'
          : 'The avatar request could not be completed.'
    throw new AvatarApiError(message, response.status)
  }

  return data
}

export async function createAvatarSession(token) {
  const session = await request('/api/avatar/session', { token })
  if (
    typeof session?.server_url !== 'string' ||
    typeof session?.room_name !== 'string' ||
    typeof session?.participant_token !== 'string'
  ) {
    throw new AvatarApiError('The server returned an invalid avatar session.')
  }
  return session
}

export async function endAvatarSession(roomName, token, keepalive = false) {
  return request(`/api/avatar/session/${encodeURIComponent(roomName)}`, {
    method: 'DELETE',
    token,
    keepalive,
  })
}
