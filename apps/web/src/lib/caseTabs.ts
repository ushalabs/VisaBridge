// Case navigation. A tab is listed only once its module is implemented end to end (no dead-end routes).
export const CASE_TABS: { slug: string; key: string }[] = [
  { slug: "", key: "overview" },
  { slug: "family", key: "family" },
  { slug: "finance", key: "finance" },
  { slug: "documents", key: "documents" },
  { slug: "bulletin", key: "bulletin" },
  { slug: "forecast", key: "forecast" },
  { slug: "status", key: "status" },
  { slug: "cspa", key: "cspa" },
  { slug: "ds260", key: "ds260" },
  { slug: "interview", key: "interview" },
  { slug: "guidance", key: "guidance" },
  { slug: "forms", key: "forms" },
];
