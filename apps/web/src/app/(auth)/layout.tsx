import { PublicFooter, PublicHeader } from "@/components/PublicHeader";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <PublicHeader />
      <main id="main" className="mx-auto max-w-md px-4 py-12">{children}</main>
      <PublicFooter />
    </>
  );
}
