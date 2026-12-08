"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { PhoneCall, Shield } from "lucide-react";

import { useAuth } from "@/lib/auth-context";
import { ApiError } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const loginSchema = z.object({
  email: z.string().email("Enter a valid corporate email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
  organization_slug: z.string().optional(),
});

type LoginFormValues = z.infer<typeof loginSchema>;

const DEMO_ACCOUNTS = [
  { label: "Super Admin", email: "superadmin@myconnect.demo", role: "Org-wide" },
  { label: "Branch Admin (BLR)", email: "blr.admin@myconnect.demo", role: "Bengaluru HQ" },
  { label: "Team Leader (BLR)", email: "blr.tl@myconnect.demo", role: "BLR Alpha Pod" },
  { label: "Employee (BLR)", email: "emp1.blr@myconnect.demo", role: "EXT-101" },
];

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
    defaultValues: { email: "", password: "", organization_slug: "apex-enterprise" },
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

  const fillDemo = (email: string) => {
    setValue("email", email);
    setValue("password", "DemoPass@123!");
    setValue("organization_slug", "apex-enterprise");
  };

  return (
    <main className="flex min-h-[100dvh] items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-900 text-white">
            <PhoneCall className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">MY CONNECT</h1>
            <p className="text-xs text-slate-500">Enterprise Telecalling ERP & CRM</p>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Sign in to your account</CardTitle>
            <CardDescription>
              Access is scoped to your organization, branch, and assigned role.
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
                <label htmlFor="organization_slug" className="text-xs font-medium text-slate-700">
                  Organization Workspace Slug
                </label>
                <Input
                  id="organization_slug"
                  placeholder="apex-enterprise"
                  {...register("organization_slug")}
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="email" className="text-xs font-medium text-slate-700">
                  Corporate Email
                </label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="name@myconnect.demo"
                  {...register("email")}
                />
                {errors.email && (
                  <p className="text-xs text-red-600">{errors.email.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="password" className="text-xs font-medium text-slate-700">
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

            <div className="mt-6 border-t border-slate-200 pt-4">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-600">
                <Shield className="h-3.5 w-3.5 text-blue-700" />
                <span>Synthetic Demo Accounts (Password: DemoPass@123!)</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    onClick={() => fillDemo(acc.email)}
                    className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-2 text-left text-xs transition hover:border-blue-300 hover:bg-blue-50"
                  >
                    <div className="font-medium text-slate-900">{acc.label}</div>
                    <div className="text-[11px] text-slate-500">{acc.role}</div>
                  </button>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}
