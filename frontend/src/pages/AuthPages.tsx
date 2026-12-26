import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Lock, Mail, ShieldCheck, Sparkles, User } from 'lucide-react'
import { useAuth } from '../app/AuthContext'
import { useToast } from '../app/ToastContext'
import { DemoModeBadge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { ErrorAlert } from '../components/ui/Feedback'
import { FieldLabel, Input } from '../components/ui/FormControls'

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address.'),
  password: z.string().min(1, 'Password is required.').max(128),
})

const registerSchema = z.object({
  full_name: z.string().min(1, 'Full name is required.').max(200),
  email: z.string().email('Enter a valid email address.'),
  password: z
    .string()
    .min(12, 'Password must be at least 12 characters.')
    .max(128, 'Password must not exceed 128 characters.'),
  organization_name: z.string().min(2, 'Organization name must be at least 2 characters.').max(200),
  workspace_name: z.string().min(2, 'Workspace name must be at least 2 characters.').max(200),
})

type LoginFormValues = z.infer<typeof loginSchema>
type RegisterFormValues = z.infer<typeof registerSchema>

function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle: string
  children: React.ReactNode
}) {
  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-500 to-violet-600 text-white shadow-xl shadow-indigo-950/60">
            <Sparkles className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">MarketPilot AI</h1>
          <p className="mt-1.5 text-sm text-slate-400">{subtitle}</p>
          <div className="mt-3 flex justify-center">
            <DemoModeBadge />
          </div>
        </div>

        <div className="mp-card rounded-2xl p-6 shadow-2xl sm:p-7">
          <h2 className="mb-5 text-lg font-semibold text-white">{title}</h2>
          {children}
        </div>

        <div className="mt-5 flex items-center justify-center gap-2 text-xs text-slate-500">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500/80" aria-hidden="true" />
          <span>Access tokens kept in memory only · HttpOnly refresh cookie</span>
        </div>
      </div>
    </div>
  )
}

export function LoginPage() {
  const { isAuthenticated, login } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const location = useLocation()
  const [submitError, setSubmitError] = useState<unknown>(null)

  const form = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  if (isAuthenticated) {
    const dest = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname ?? '/'
    return <Navigate to={dest} replace />
  }

  const onSubmit = form.handleSubmit(async (values) => {
    setSubmitError(null)
    try {
      await login(values)
      toast.success('Welcome back', 'Signed in to MarketPilot AI.')
      const dest =
        (location.state as { from?: { pathname?: string } } | null)?.from?.pathname ?? '/'
      navigate(dest, { replace: true })
    } catch (error) {
      setSubmitError(error)
    }
  })

  return (
    <AuthShell
      title="Sign in to your account"
      subtitle="Multi-agent AI marketing operations platform"
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {submitError ? <ErrorAlert title="Sign-in failed" error={submitError} /> : null}

        <FieldLabel htmlFor="login-email" label="Email address" error={form.formState.errors.email?.message}>
          <div className="relative">
            <Mail className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-500" aria-hidden="true" />
            <Input
              id="login-email"
              type="email"
              autoComplete="email"
              placeholder="you@company.com"
              className="pl-9"
              {...form.register('email')}
            />
          </div>
        </FieldLabel>

        <FieldLabel
          htmlFor="login-password"
          label="Password"
          error={form.formState.errors.password?.message}
        >
          <div className="relative">
            <Lock className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-500" aria-hidden="true" />
            <Input
              id="login-password"
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password"
              className="pl-9"
              {...form.register('password')}
            />
          </div>
        </FieldLabel>

        <Button type="submit" size="lg" isLoading={form.formState.isSubmitting} className="w-full">
          Sign In
        </Button>

        <p className="pt-2 text-center text-sm text-slate-400">
          Need a Demo workspace?{' '}
          <Link to="/register" className="font-medium text-indigo-400 hover:text-indigo-300">
            Create an account
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}

export function RegisterPage() {
  const { isAuthenticated, register: registerAccount } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const [submitError, setSubmitError] = useState<unknown>(null)

  const form = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: '',
      email: '',
      password: '',
      organization_name: '',
      workspace_name: 'Demo Workspace',
    },
  })

  if (isAuthenticated) {
    return <Navigate to="/" replace />
  }

  const onSubmit = form.handleSubmit(async (values) => {
    setSubmitError(null)
    try {
      await registerAccount(values)
      toast.success('Account created', 'Your Demo Mode organization and workspace are ready.')
      navigate('/', { replace: true })
    } catch (error) {
      setSubmitError(error)
    }
  })

  return (
    <AuthShell
      title="Create your Demo Mode account"
      subtitle="Provisions your organization, owner membership, and simulated workspace"
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {submitError ? <ErrorAlert title="Registration failed" error={submitError} /> : null}

        <FieldLabel
          htmlFor="reg-name"
          label="Full name"
          error={form.formState.errors.full_name?.message}
        >
          <div className="relative">
            <User className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-500" aria-hidden="true" />
            <Input
              id="reg-name"
              autoComplete="name"
              placeholder="Alex Rivera"
              className="pl-9"
              {...form.register('full_name')}
            />
          </div>
        </FieldLabel>

        <FieldLabel
          htmlFor="reg-email"
          label="Work email"
          error={form.formState.errors.email?.message}
        >
          <Input
            id="reg-email"
            type="email"
            autoComplete="email"
            placeholder="alex@company.com"
            {...form.register('email')}
          />
        </FieldLabel>

        <FieldLabel
          htmlFor="reg-password"
          label="Password"
          hint="Min 12 chars"
          error={form.formState.errors.password?.message}
        >
          <Input
            id="reg-password"
            type="password"
            autoComplete="new-password"
            placeholder="Choose a strong password"
            {...form.register('password')}
          />
        </FieldLabel>

        <FieldLabel
          htmlFor="reg-org"
          label="Organization name"
          error={form.formState.errors.organization_name?.message}
        >
          <Input
            id="reg-org"
            placeholder="Northstar Roasters"
            {...form.register('organization_name')}
          />
        </FieldLabel>

        <FieldLabel
          htmlFor="reg-ws"
          label="Initial workspace name"
          hint="Demo Mode only"
          error={form.formState.errors.workspace_name?.message}
        >
          <Input
            id="reg-ws"
            placeholder="Demo Workspace"
            {...form.register('workspace_name')}
          />
        </FieldLabel>

        <Button type="submit" size="lg" isLoading={form.formState.isSubmitting} className="w-full">
          Create Demo Workspace
        </Button>

        <p className="pt-2 text-center text-sm text-slate-400">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-indigo-400 hover:text-indigo-300">
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}
