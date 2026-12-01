import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Field, Input } from '@/components/ui/input'
import { api, unwrap } from '@/lib/api'
import { setTokens } from '@/lib/auth'

import { AuthCard } from './AuthCard'

export default function RegisterPage() {
  const navigate = useNavigate()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [localError, setLocalError] = useState<string | null>(null)

  const register = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/api/v1/auth/register', {
          body: { email, full_name: fullName, password },
        }),
      ),
    onSuccess: (tokens) => {
      setTokens(tokens)
      toast.success('Account created. Ready to get grilled?')
      void navigate('/app/setup', { replace: true })
    },
  })

  function submit() {
    if (!fullName.trim()) {
      setLocalError('Please tell us your name.')
      return
    }
    if (password.length < 8) {
      setLocalError('Use at least 8 characters for your password.')
      return
    }
    setLocalError(null)
    register.mutate()
  }

  return (
    <AuthCard
      title="Create your account"
      subtitle="Free mock interviews grounded in your own resume."
      submitLabel="Create account"
      pending={register.isPending}
      error={localError ?? register.error?.message}
      onSubmit={submit}
      footer={
        <>
          Already have an account?{' '}
          <Link className="text-accent font-medium hover:underline" to="/login">
            Log in
          </Link>
        </>
      }
    >
      <Field label="Full name" htmlFor="name">
        <Input
          id="name"
          autoComplete="name"
          required
          value={fullName}
          onChange={(e) => {
            setFullName(e.target.value)
          }}
        />
      </Field>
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
      <Field label="Password" htmlFor="password" hint="At least 8 characters.">
        <Input
          id="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={8}
          value={password}
          onChange={(e) => {
            setPassword(e.target.value)
          }}
        />
      </Field>
    </AuthCard>
  )
}
