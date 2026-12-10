"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Dumbbell, Shield } from "lucide-react";

import { useAuth } from "@/lib/auth-context";
import { ApiError } from "@/lib/api-client";
import { BRAND, SAMPLE_SIGNIN_ACCOUNTS } from "@/lib/brand";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const loginSchema = z.object({
  email: z.string().email("Enter a valid studio email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
  organization_slug: z.string().optional(),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "", organization_slug: BRAND.defaultWorkspaceSlug },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const user = await login(values.email, values.password, values.organization_slug);
      if (user.role === "employee") {
        router.push("/workspace");
      } else {
        router.push("/dashboard");
      }
    } catch (err) {
      setServerError(
        err instanceof ApiError ? err.message : "Unable to sign in. Verify API connection."
      );
    }
  };

  const fillAccount = (email: string) => {
    setValue("email", email);
    setValue("password", "DemoPass@123!");
    setValue("organization_slug", BRAND.defaultWorkspaceSlug);
  };

  return (
    <main className="flex min-h-[100dvh] flex-col justify-between bg-[var(--background)] px-4 py-10 text-[var(--text-body)]">
      <div className="mx-auto w-full max-w-md space-y-5 my-auto">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-blue-700 text-white shadow-[0_4px_12px_-2px_rgba(37,99,235,0.32)]">
              <Dumbbell className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-[var(--foreground)]">{BRAND.appName}</h1>
              <p className="text-xs text-[var(--muted-foreground)]">
                {BRAND.orgName} • {BRAND.city}
              </p>
            </div>
          </div>
          <Link
            href="/enquiry"
            className="rounded-xl border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800 hover:bg-blue-100"
          >
            Book a Free Trial
          </Link>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Sign in to {BRAND.orgName}</CardTitle>
            <CardDescription>
              Access is scoped to your studio, team, and assigned fitness role.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              {serverError && (
                <div
                  role="alert"
                  className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                >
                  {serverError}
                </div>
              )}

              <div className="space-y-1.5">
                <label htmlFor="organization_slug" className="text-xs font-medium text-[var(--text-body)]">
                  Studio Workspace Slug
                </label>
                <Input
                  id="organization_slug"
                  placeholder={BRAND.defaultWorkspaceSlug}
                  {...register("organization_slug")}
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="email" className="text-xs font-medium text-[var(--text-body)]">
                  Studio Email
                </label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="name@slamfit.example"
                  {...register("email")}
                />
                {errors.email && (
                  <p className="text-xs text-red-600">{errors.email.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="password" className="text-xs font-medium text-[var(--text-body)]">
                  Password
                </label>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="••••••••"
                  {...register("password")}
                />
                {errors.password && (
                  <p className="text-xs text-red-600">{errors.password.message}</p>
                )}
              </div>

              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? "Signing in..." : "Sign in"}
              </Button>
            </form>

            {process.env.NEXT_PUBLIC_SHOW_SAMPLE_ACCOUNTS === "true" && (
              <div className="mt-6 border-t border-[var(--border)] pt-4">
                <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-[var(--text-body)]">
                  <Shield className="h-3.5 w-3.5 text-blue-700" />
                  <span>Quick Studio Sign-In (Sample Accounts)</span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {SAMPLE_SIGNIN_ACCOUNTS.map((acc) => (
                    <button
                      key={acc.email}
                      type="button"
                      onClick={() => fillAccount(acc.email)}
                      className="rounded-xl border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-2.5 text-left text-xs transition hover:border-blue-300 hover:bg-[var(--surface-muted)]"
                    >
                      <div className="font-semibold text-[var(--foreground)]">{acc.label}</div>
                      <div className="text-[11px] text-[var(--muted-foreground)]">{acc.scope}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <footer className="pt-6 text-center text-xs text-[var(--muted-foreground)]">
        {BRAND.disclaimerFooter}
      </footer>
    </main>
  );
}
