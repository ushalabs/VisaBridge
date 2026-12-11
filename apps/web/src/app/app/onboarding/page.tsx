"use client";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Alert, Field, PageHeader } from "@/components/ui";
import { api, fieldErrors } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function Onboarding() {
  const { user, refresh, setLang } = useSession();
  const router = useRouter();
  const [errors, setErrors] = useState<Record<string, string>>({});
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    try {
      await api("/api/me/onboarding", { method: "PUT", json: { ...f, consular_post: f.consular_post || null } });
      setLang(f.language as never);
      await refresh();
      router.push("/app");
    } catch (err) {
      setErrors(Object.keys(fieldErrors(err)).length ? fieldErrors(err) : { _form: (err as Error).message });
    }
  }
  return (
    <>
      <PageHeader title="Your profile" subtitle="Only what is needed to tailor information. You can change it later." />
      {errors._form && <Alert tone="danger">{errors._form}</Alert>}
      <form onSubmit={submit} className="panel grid max-w-xl gap-4 p-5">
        <Field label="Destination" name="destination_country" hint="Only the United States is supported today. Canada, UK and Australia are planned.">
          <select id="destination_country" name="destination_country" defaultValue={user?.destination_country ?? "US"}>
            <option value="US">United States</option>
          </select>
        </Field>
        <Field label="Pathway" name="pathway">
          <select id="pathway" name="pathway" defaultValue={user?.pathway ?? "family_F4"}>
            <option value="family_F4">Family — F4 (sibling of US citizen)</option>
            <option value="family_other">Family — other preference category</option>
            <option value="immediate_relative">Immediate relative</option>
          </select>
        </Field>
        <Field label="Current stage" name="current_stage">
          <select id="current_stage" name="current_stage" defaultValue={user?.current_stage ?? "nvc_processing"}>
            <option value="petition_pending">Petition pending</option><option value="petition_approved">Petition approved</option>
            <option value="nvc_processing">At the National Visa Center</option><option value="documentarily_qualified">Documentarily qualified</option>
            <option value="interview_scheduled">Interview scheduled</option>
          </select>
        </Field>
        <Field label="Country of chargeability" name="chargeability_country" error={errors.chargeability_country} hint="Usually country of birth; it can differ. Two-letter code.">
          <input id="chargeability_country" name="chargeability_country" defaultValue={user?.chargeability_country ?? "PK"} maxLength={2} />
        </Field>
        <Field label="Consular post" name="consular_post"><input id="consular_post" name="consular_post" defaultValue={user?.consular_post ?? "Islamabad"} /></Field>
        <Field label="Language" name="language">
          <select id="language" name="language" defaultValue={user?.language ?? "en"}>
            <option value="en">English</option><option value="ur">اردو</option><option value="ur-Latn">Roman Urdu</option>
          </select>
        </Field>
        <button className="btn btn-primary w-fit">Save</button>
      </form>
    </>
  );
}
