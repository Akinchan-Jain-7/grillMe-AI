import { FileSearch, Flame, GitBranch, MessageSquareQuote, Mic, TrendingUp } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { api, unwrap } from '@/lib/api'
import { setTokens } from '@/lib/auth'

const FEATURES = [
  {
    icon: FileSearch,
    title: 'Resume + JD match',
    text: 'See your match score and exactly which required skills are missing before you walk in.',
  },
  {
    icon: GitBranch,
    title: 'Project deep-dive',
    text: '"Why Postgres over MongoDB?" "What breaks at 10x users?" Get grilled on your own projects.',
  },
  {
    icon: MessageSquareQuote,
    title: 'Real follow-ups',
    text: 'Give a shallow answer and the interviewer digs deeper, just like the real thing.',
  },
  {
    icon: Flame,
    title: 'Honest scoring',
    text: 'Rubric scores, specific feedback and an ideal-answer outline with sources for every answer.',
  },
  {
    icon: Mic,
    title: 'Text or voice',
    text: 'Type your answers or speak them, with a timer to keep you sharp.',
  },
  {
    icon: TrendingUp,
    title: 'Practice that sticks',
    text: 'Spaced repetition brings back your weak topics until they are not weak anymore.',
  },
]

export default function LandingPage() {
  const navigate = useNavigate()
  const demo = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/v1/auth/demo')),
    onSuccess: (tokens) => {
      setTokens(tokens)
      void navigate('/app')
    },
    onError: (e) => toast.error(e.message),
  })
  return (
    <div className="mx-auto max-w-6xl px-4">
      <section className="flex flex-col items-center gap-6 py-16 text-center sm:py-24">
        <span className="border-border text-muted-foreground rounded-full border px-3 py-1 text-xs">
          AI mock interviews grounded in your resume
        </span>
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight sm:text-6xl">
          The AI interviewer that <span className="text-accent">grills you</span> on your own
          resume.
        </h1>
        <p className="text-muted-foreground max-w-2xl text-lg">
          Upload your resume, paste the job description, and face an interviewer that knows your
          projects, your skill gaps and when you're bluffing. Ready to get grilled?
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Button asChild size="lg">
            <Link to="/register">Start for free</Link>
          </Button>
          <Button
            size="lg"
            variant="secondary"
            loading={demo.isPending}
            onClick={() => {
              demo.mutate()
            }}
          >
            Try the demo
          </Button>
        </div>
        <p className="text-muted-foreground text-sm">
          Already have an account?{' '}
          <Link to="/login" className="text-accent font-medium hover:underline">
            Log in
          </Link>
        </p>
      </section>

      <section aria-labelledby="features" className="pb-16">
        <h2 id="features" className="sr-only">
          Features
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <Card key={title} className="p-5">
              <Icon className="text-accent size-5" aria-hidden />
              <h3 className="mt-3 font-semibold">{title}</h3>
              <p className="text-muted-foreground mt-1 text-sm">{text}</p>
            </Card>
          ))}
        </div>
      </section>

      <section aria-labelledby="how" className="pb-24">
        <h2 id="how" className="text-center text-2xl font-semibold">
          How it works
        </h2>
        <ol className="mx-auto mt-8 grid max-w-4xl gap-4 sm:grid-cols-3">
          {[
            ['Upload', 'Your resume (PDF or DOCX) and the job description.'],
            ['Interview', 'Pick a preset or build your own round. Answer by text or voice.'],
            ['Improve', 'Get a report, study the ideal answers, practise weak topics daily.'],
          ].map(([title, text], i) => (
            <li key={title} className="border-border rounded-xl border p-5">
              <span className="text-accent text-sm font-semibold">Step {i + 1}</span>
              <p className="mt-1 font-semibold">{title}</p>
              <p className="text-muted-foreground mt-1 text-sm">{text}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}
