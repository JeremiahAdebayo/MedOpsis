import { API_BASE_URL } from './api.js'

const TOKEN_TYPE = 'bearer'

export class AuthApiError extends Error {
  constructor(message, { status = 0, fieldErrors = {} } = {}) {
    super(message)
    this.name = 'AuthApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

function validationDetails(detail) {
  if (!Array.isArray(detail)) {
    return { message: typeof detail === 'string' ? detail : null, fieldErrors: {} }
  }

  const fieldErrors = {}
  for (const item of detail) {
    if (!item || typeof item !== 'object') continue
    const location = Array.isArray(item.loc) ? item.loc : []
    const field = location[location.length - 1]
    if (typeof field === 'string' && typeof item.msg === 'string') {
      fieldErrors[field] = item.msg
    }
  }

  return {
    message: Object.values(fieldErrors)[0] || 'Please check the information provided.',
    fieldErrors,
  }
}

async function request(path, { method = 'GET', body, token } = {}) {
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    })
  } catch {
    throw new AuthApiError(
      'Unable to reach MedOpsis. Check your connection and try again.',
    )
  }

  let data
  try {
    data = await response.json()
  } catch {
    throw new AuthApiError(
      'The server returned an unexpected response. Please try again.',
      { status: response.status },
    )
  }

  if (!response.ok) {
    const parsed = validationDetails(data?.detail)
    const message =
      response.status >= 500
        ? 'The service is temporarily unavailable. Please try again.'
        : parsed.message || 'The request could not be completed.'
    throw new AuthApiError(message, {
      status: response.status,
      fieldErrors: response.status >= 500 ? {} : parsed.fieldErrors,
    })
  }

  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new AuthApiError('The server returned an unexpected response.', {
      status: response.status,
    })
  }

  return data
}

function isUserResponse(user) {
  return (
    user &&
    Number.isInteger(user.id) &&
    typeof user.full_name === 'string' &&
    typeof user.email === 'string' &&
    typeof user.created_at === 'string'
  )
}

export async function signup({ full_name, email, password }) {
  const user = await request('/api/auth/signup', {
    method: 'POST',
    body: { full_name, email, password },
  })
  if (!isUserResponse(user)) {
    throw new AuthApiError('The server returned an unexpected signup response.')
  }
  return user
}

export async function login({ email, password }) {
  const result = await request('/api/auth/login', {
    method: 'POST',
    body: { email, password },
  })
  if (
    typeof result.access_token !== 'string' ||
    result.access_token.length === 0 ||
    result.token_type !== TOKEN_TYPE
  ) {
    throw new AuthApiError('The server returned an unexpected login response.')
  }
  return result
}

export async function getCurrentUser(token) {
  const user = await request('/api/auth/me', { token })
  if (!isUserResponse(user)) {
    throw new AuthApiError('The server returned an unexpected user response.')
  }
  return user
}

export async function logout(token) {
  return request('/api/auth/logout', { method: 'POST', token })
}
