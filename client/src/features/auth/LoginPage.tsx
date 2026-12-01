import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'

import { Field, Input } from '@/components/ui/input'
import { api, unwrap } from '@/lib/api'
import { setTokens } from '@/lib/auth'

import { AuthCard } from './AuthCard'

export default function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? '/app'
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  const login = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST('/api/v1/auth/login', { body: { email, password } })),
    onSuccess: (tokens) => {
      setTokens(tokens)
      void navigate(from, { replace: true })
    },
  })

  return (
    <AuthCard
      title="Welcome back"
      subtitle="Log in to keep getting grilled."
      submitLabel="Log in"
      pending={login.isPending}
      error={login.error?.message}
      onSubmit={() => {
        login.mutate()
      }}
      footer={
        <>
          New here?{' '}
          <Link className="text-accent font-medium hover:underline" to="/register">
            Create an account
          </Link>
        </>
      }
    >
      <Field label="Email" htmlFor="email">
        <Input
          id="email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => {
            setEmail(e.target.value)
          }}
        />
      </Field>
      <Field label="Password" htmlFor="password">
        <Input
          id="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => {
            setPassword(e.target.value)
          }}
        />
      </Field>
      <Link to="/forgot" className="text-muted-foreground -mt-2 self-end text-xs hover:underline">
        Forgot password?
      </Link>
    </AuthCard>
  )
}
