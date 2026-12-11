// Case navigation. A tab is listed only once its module is implemented end to end (no dead-end routes).
export const CASE_TABS: { slug: string; key: string }[] = [
  { slug: "", key: "overview" },
  { slug: "family", key: "family" },
  { slug: "finance", key: "finance" },
  { slug: "documents", key: "documents" },
  { slug: "forms", key: "forms" },
];
