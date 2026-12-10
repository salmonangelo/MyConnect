"use client";

import React, { useState } from "react";
import Link from "next/link";
import { CheckCircle2, Dumbbell, Flame, ShieldCheck } from "lucide-react";
import { API_BASE_URL } from "@/lib/api-client";
import { BRAND, SLAM_SERVICES } from "@/lib/brand";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";

export default function PublicEnquiryPage() {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [age, setAge] = useState("");
  const [goal, setGoal] = useState<string>(SLAM_SERVICES[0]);
  const [location, setLocation] = useState("600010");
  const [consent, setConsent] = useState(false);
  const [websiteHp, setWebsiteHp] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedRef, setSubmittedRef] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (!name.trim() || !phone.trim()) {
      setErrorMsg("Please enter your name and mobile number.");
      return;
    }
    const parsedAge = Number(age);
    if (!parsedAge || parsedAge < 18 || parsedAge > 100) {
      setErrorMsg("Trial bookings require participants to be 18 or older.");
      return;
    }
    if (!consent) {
      setErrorMsg("Please accept the callback consent checkbox to book your free trial.");
      return;
    }

    setSubmitting(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/public/enquiries`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          organization_slug: BRAND.defaultWorkspaceSlug,
          name: name.trim(),
          phone: phone.trim(),
          age: parsedAge,
          goal,
          location: location.trim(),
          consent: true,
          website_hp: websiteHp,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(data.detail || "Unable to submit enquiry right now.");
      }
      setSubmittedRef(String(data.reference_id || "RECEIVED"));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to submit enquiry.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-[100dvh] flex-col justify-between bg-zinc-950 text-zinc-100">
      <header className="border-b border-zinc-800 bg-zinc-950/90 px-4 py-4">
        <div className="mx-auto flex max-w-4xl items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-red-600 text-white">
              <Dumbbell className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-white">{BRAND.orgName}</div>
              <div className="text-xs text-zinc-400">Chennai Unisex Fitness &amp; Franchise Network</div>
            </div>
          </div>
          <Link
            href="/login"
            className="rounded-md border border-zinc-700 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-900"
          >
            Staff Sign In
          </Link>
        </div>
      </header>

      <section className="mx-auto grid w-full max-w-4xl grid-cols-1 gap-8 px-4 py-10 md:grid-cols-12 md:items-center">
        <div className="space-y-4 md:col-span-6">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-red-500/40 bg-red-600/15 px-3 py-1 text-xs font-semibold text-red-400">
            <Flame className="h-3.5 w-3.5" />
            Expanding Across Chennai
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
            Train Harder. Book a Free Trial Today.
          </h1>
          <p className="text-sm leading-relaxed text-zinc-400">
            Experience guided Functional Training, Fitness Bootcamp, Body Transformation, Weight Loss,
            or Weight Gain coaching at your nearest Chennai studio — or enquire about owning a SLAM
            franchise.
          </p>
          <div className="grid grid-cols-2 gap-2 pt-2 text-xs text-zinc-300">
            {SLAM_SERVICES.map((svc) => (
              <div
                key={svc}
                className="rounded-md border border-zinc-800 bg-zinc-900/70 px-3 py-2 font-medium"
              >
                {svc}
              </div>
            ))}
            <div className="rounded-md border border-red-900/60 bg-red-950/30 px-3 py-2 font-semibold text-red-300">
              Franchise Enquiry
            </div>
          </div>
        </div>

        <Card className="border-zinc-800 bg-white text-zinc-900 md:col-span-6">
          <CardHeader>
            <CardTitle>Book a Free Trial</CardTitle>
            <CardDescription>
              A Fitness Consultant from your nearest Chennai studio will call you shortly.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {submittedRef ? (
              <div
                data-testid="enquiry-success"
                className="space-y-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"
              >
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  Trial Request Received
                </div>
                <p className="text-xs text-emerald-800">
                  Reference ID: <span className="font-mono-telemetry font-semibold">{submittedRef}</span>.
                  Thank you, {name}. Our nearest Chennai studio team has received your {goal} enquiry.
                </p>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setSubmittedRef(null);
                    setName("");
                    setPhone("");
                    setAge("");
                    setConsent(false);
                  }}
                >
                  Submit Another Enquiry
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-3.5">
                {errorMsg && (
                  <div
                    role="alert"
                    className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                  >
                    {errorMsg}
                  </div>
                )}

                {/* Honeypot field hidden from human users */}
                <input
                  type="text"
                  name="website_hp"
                  tabIndex={-1}
                  autoComplete="off"
                  value={websiteHp}
                  onChange={(e) => setWebsiteHp(e.target.value)}
                  className="hidden"
                  aria-hidden="true"
                />

                <div className="space-y-1">
                  <label htmlFor="trial-name" className="text-xs font-medium text-zinc-700">
                    Full Name
                  </label>
                  <Input
                    id="trial-name"
                    placeholder="Karthik Sundaram"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label htmlFor="trial-phone" className="text-xs font-medium text-zinc-700">
                      Mobile Number
                    </label>
                    <Input
                      id="trial-phone"
                      placeholder="+91 90001 00000"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="trial-age" className="text-xs font-medium text-zinc-700">
                      Age (18+)
                    </label>
                    <Input
                      id="trial-age"
                      type="number"
                      min={1}
                      max={100}
                      placeholder="26"
                      value={age}
                      onChange={(e) => setAge(e.target.value)}
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <label htmlFor="trial-goal" className="text-xs font-medium text-zinc-700">
                    Fitness Goal / Enquiry Type
                  </label>
                  <Select
                    id="trial-goal"
                    value={goal}
                    onChange={(e) => setGoal(e.target.value)}
                  >
                    {SLAM_SERVICES.map((svc) => (
                      <option key={svc} value={svc}>
                        {svc}
                      </option>
                    ))}
                    <option value="Franchise Enquiry">Franchise Enquiry</option>
                  </Select>
                </div>

                <div className="space-y-1">
                  <label htmlFor="trial-location" className="text-xs font-medium text-zinc-700">
                    Chennai Area or Pincode
                  </label>
                  <Input
                    id="trial-location"
                    placeholder="Kilpauk / 600010"
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                  />
                </div>

                <label className="flex items-start gap-2 text-xs text-zinc-600">
                  <input
                    id="trial-consent"
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-zinc-300 text-red-600"
                  />
                  <span>
                    I consent to receive a trial-booking call from a Chennai studio consultant.
                  </span>
                </label>

                <Button type="submit" className="w-full" disabled={submitting}>
                  <ShieldCheck className="h-4 w-4" />
                  {submitting ? "Submitting..." : "Book My Free Trial"}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </section>

      <footer className="border-t border-zinc-900 px-4 py-4 text-center text-xs text-zinc-500">
        {BRAND.disclaimerFooter}
      </footer>
    </main>
  );
}
