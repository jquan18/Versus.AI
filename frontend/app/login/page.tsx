'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { createClient } from '@/lib/supabase/client';

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isSignUp, setIsSignUp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setLoading(true);

    const supabase = createClient();

    try {
      if (isSignUp) {
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
        });

        if (error) {
          setError(error.message);
        } else if (data.session) {
          setSuccess('Account created! Signing in...');
          router.refresh();
          router.push('/dashboard');
        } else {
          setSuccess('Account created! Please check your email to confirm.');
        }
      } else {
        const { error } = await supabase.auth.signInWithPassword({
          email,
          password,
        });

        if (error) {
          setError(error.message);
        } else {
          router.refresh();
          router.push('/dashboard');
        }
      }
    } catch (err) {
      setError('An unexpected error occurred.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex items-center justify-center px-4 cyber-grid">
      {/* Background blobs */}
      <div className="absolute inset-0 pointer-events-none overflow-hidden">
        <div className="absolute top-1/4 left-1/4 w-[500px] h-[500px] rounded-full bg-primary/5 blur-[120px]" />
        <div className="absolute bottom-1/4 right-1/4 w-[400px] h-[400px] rounded-full bg-magenta/5 blur-[100px]" />
      </div>

      <div className="relative z-10 w-full max-w-md">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center gap-3 mb-4">
            <div className="w-10 h-10 rounded-lg bg-primary/20 border border-primary shadow-glow-sm flex items-center justify-center">
              <span className="material-icons text-primary text-2xl">hub</span>
            </div>
            <h1 className="font-bold text-2xl tracking-wider text-white">
              VERSUS<span className="text-primary">.AI</span>
            </h1>
          </div>
          <p className="font-mono text-xs text-primary/60 tracking-[0.2em] uppercase">
            Autonomous Mission Control
          </p>
        </div>

        {/* Card */}
        <div className="bg-surface-dark border border-primary/20 rounded-xl p-8 shadow-glow">
          <h2 className="text-lg font-bold text-white mb-6 text-center tracking-wide uppercase">
            {isSignUp ? 'Create Account' : 'Sign In'}
          </h2>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block font-mono text-xs text-text-muted uppercase tracking-wider mb-2">
                Email
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full px-4 py-3 bg-surface-darker border border-primary/20 rounded-lg text-text-primary font-mono text-sm focus:outline-none focus:border-primary/50 transition-colors"
                placeholder="operator@versus.ai"
              />
            </div>

            <div>
              <label className="block font-mono text-xs text-text-muted uppercase tracking-wider mb-2">
                Password
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={6}
                className="w-full px-4 py-3 bg-surface-darker border border-primary/20 rounded-lg text-text-primary font-mono text-sm focus:outline-none focus:border-primary/50 transition-colors"
                placeholder="••••••••"
              />
            </div>

            {error && (
              <div className="bg-danger/10 border border-danger/30 rounded-lg px-4 py-3">
                <p className="font-mono text-xs text-danger">{error}</p>
              </div>
            )}

            {success && (
              <div className="bg-success/10 border border-success/30 rounded-lg px-4 py-3">
                <p className="font-mono text-xs text-success">{success}</p>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 bg-primary text-black font-mono text-sm uppercase tracking-wider rounded-lg shadow-glow-lg hover:brightness-110 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? 'Processing...' : isSignUp ? 'Create Account' : 'Sign In'}
            </button>
          </form>

          <div className="mt-6 text-center">
            <button
              onClick={() => {
                setIsSignUp(!isSignUp);
                setError(null);
                setSuccess(null);
              }}
              className="font-mono text-xs text-text-muted hover:text-primary transition-colors"
            >
              {isSignUp ? 'Already have an account? Sign In' : "Don't have an account? Create one"}
            </button>
          </div>
        </div>

        {/* Back to landing */}
        <div className="text-center mt-6">
          <button
            onClick={() => router.push('/')}
            className="font-mono text-xs text-text-faint hover:text-primary transition-colors"
          >
            Back to Home
          </button>
        </div>
      </div>
    </div>
  );
}
