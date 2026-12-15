import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'
import { clearSession } from '../src/api.js'

afterEach(() => {
  cleanup()
  clearSession()
  sessionStorage.clear()
  window.location.hash = ''
})
