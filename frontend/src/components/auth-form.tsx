"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Coins, ShieldCheck } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Button, ErrorBox, Field, Input } from "@/components/ui";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { user, loading, login, register } = useAuth();
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  useEffect(() => {
    if (!loading && user) router.replace("/");
  }, [loading, user, router]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (isLogin) await login(email, password);
      else await register(name, email, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
      setBusy(false);
    }
  }

  return (
    <div className="ambient flex min-h-screen items-center justify-center px-4 py-10">
      <div className="fade-up w-full max-w-md">
        <div className="mb-8 flex items-center justify-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-violet-500 to-indigo-600 shadow-lg shadow-violet-600/20">
            <Coins size={25} className="text-white" />
          </div>
          <p className="text-3xl font-bold tracking-tight">
            Worthly<span className="text-violet-400">.</span>
          </p>
        </div>

        <form onSubmit={submit} className="glass holo space-y-5 rounded-2xl p-7 sm:p-8">
          <div>
            <h1 className="text-xl font-semibold text-white">{isLogin ? "Welcome back" : "Create your account"}</h1>
            <p className="mt-1.5 text-sm text-gray-500">
              {isLogin ? "Sign in to see where your subscription money goes." : "Start understanding your recurring spending."}
            </p>
          </div>

          {error && <ErrorBox message={error} />}

          {!isLogin && (
            <Field label="Your name">
              <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} autoComplete="name" placeholder="Alex Morgan" />
            </Field>
          )}
          <Field label="Email">
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" placeholder="you@example.com" />
          </Field>
          <Field label="Password" hint={isLogin ? undefined : "At least 8 characters."}>
            <Input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={isLogin ? 1 : 8}
              maxLength={128}
              autoComplete={isLogin ? "current-password" : "new-password"}
            />
          </Field>

          <Button type="submit" loading={busy} className="w-full">
            {isLogin ? "Sign in" : "Create account"}
          </Button>

          <p className="text-center text-sm text-gray-500">
            {isLogin ? "New to Worthly? " : "Already have an account? "}
            <Link href={isLogin ? "/register" : "/login"} className="font-medium text-violet-300 hover:text-violet-200">
              {isLogin ? "Create an account" : "Sign in"}
            </Link>
          </p>
        </form>

        <p className="mt-6 flex items-center justify-center gap-2 text-xs text-gray-600">
          <ShieldCheck size={14} /> Worthly never asks for bank logins. You upload statements yourself.
        </p>
      </div>
    </div>
  );
}
