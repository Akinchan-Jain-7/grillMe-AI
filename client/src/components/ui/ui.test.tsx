import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { Button } from './button'
import { ErrorState } from './feedback'
import { ScoreRing } from './score-ring'
import { SkillChip } from './skill-chip'
import { applyTheme } from '@/lib/theme'

import { ThemeToggle } from './theme-toggle'

describe('ScoreRing', () => {
  it('announces the score for screen readers', () => {
    render(<ScoreRing score={7.25} label="overall" />)
    expect(screen.getByRole('img', { name: 'overall: 7.3 out of 10' })).toBeInTheDocument()
  })
  it('shows whole numbers for match scores out of 100', () => {
    render(<ScoreRing score={56} outOf={100} label="match" />)
    expect(screen.getByText('56')).toBeInTheDocument()
  })
})

describe('SkillChip', () => {
  it('tells screen readers whether the skill is missing', () => {
    render(<SkillChip skill="kubernetes" matched={false} />)
    expect(screen.getByText('Missing:', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('kubernetes')).toBeInTheDocument()
  })
})

describe('Button', () => {
  it('renders its single child as the element when asChild is set', () => {
    render(
      <Button asChild>
        <a href="/register">Sign up</a>
      </Button>,
    )
    expect(screen.getByRole('link', { name: 'Sign up' })).toHaveAttribute('href', '/register')
  })
  it('is disabled while loading', () => {
    render(<Button loading>Save</Button>)
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  })
})

describe('ErrorState', () => {
  it('offers a retry', async () => {
    const retry = vi.fn()
    render(<ErrorState message="Boom" onRetry={retry} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Boom')
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(retry).toHaveBeenCalledOnce()
  })
})

describe('ThemeToggle', () => {
  afterEach(() => {
    applyTheme('system')
  })
  it('cycles system -> light -> dark -> system and remembers the choice', async () => {
    render(<ThemeToggle />)
    const button = screen.getByRole('button', { name: /theme: follows your system/i })
    await userEvent.click(button)
    expect(document.documentElement).toHaveClass('light')
    expect(localStorage.getItem('grillme.theme')).toBe('light')
    await userEvent.click(button)
    expect(document.documentElement).toHaveClass('dark')
    await userEvent.click(button)
    expect(document.documentElement).not.toHaveClass('dark')
    expect(localStorage.getItem('grillme.theme')).toBeNull()
  })
})
