import { API_BASE_URL } from './api.js'

export class ChatApiError extends Error {
  constructor(message, { status = 0, fieldErrors = {} } = {}) {
    super(message)
    this.name = 'ChatApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

function validationDetails(detail) {
  if (!Array.isArray(detail)) {
    return typeof detail === 'string' ? detail : null
  }
  const messages = detail
    .map((item) => (item && typeof item.msg === 'string' ? item.msg : null))
    .filter(Boolean)
  return messages[0] || 'Please check your message and try again.'
}

export async function sendChatMessage({
  message,
  language,
  conversationId,
  token,
  signal,
}) {
  if (!token) {
    throw new ChatApiError('Your session has expired. Please sign in again.', {
      status: 401,
    })
  }

  const body = { message, language }
  if (conversationId) body.conversation_id = conversationId

  let response
  try {
    response = await fetch(`${API_BASE_URL}/api/chat`, {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(body),
      signal,
    })
  } catch {
    if (signal?.aborted) {
      throw new ChatApiError('The request was cancelled.')
    }
    throw new ChatApiError(
      'Unable to reach MedOpsis. Check your connection and try again.',
    )
  }

  let data
  try {
    data = await response.json()
  } catch {
    throw new ChatApiError(
      'The server returned an unexpected response. Please try again.',
      { status: response.status },
    )
  }

  if (!response.ok) {
    const detail = validationDetails(data?.detail)
    const message =
      response.status === 401
        ? 'Your session has expired. Please sign in again.'
        : response.status === 502 || response.status === 503
          ? detail || 'The medical AI service is temporarily unavailable.'
          : response.status >= 500
            ? 'The medical AI service is temporarily unavailable. Please try again.'
            : detail || 'Your message could not be sent.'
    throw new ChatApiError(message, { status: response.status })
  }

  if (
    !data ||
    typeof data !== 'object' ||
    typeof data.conversation_id !== 'string' ||
    !data.conversation_id ||
    typeof data.response !== 'string' ||
    !data.response.trim()
  ) {
    throw new ChatApiError('The server returned an unexpected chat response.', {
      status: response.status,
    })
  }

  return {
    conversationId: data.conversation_id,
    response: data.response,
  }
}
