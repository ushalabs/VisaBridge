// Interface strings and short informational copy. Urdu text here is interface/explanatory text only;
// legal instructions are always shown in their official English form with links, never machine-translated.
export type Lang = "en" | "ur" | "ur-Latn";
export const LANGS: { code: Lang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "ur", label: "اردو" },
  { code: "ur-Latn", label: "Roman Urdu" },
];

type Dict = Record<string, string>;
const en: Dict = {
  dashboard: "Dashboard", cases: "Cases", account: "Account", signOut: "Sign out", newCase: "New case",
  overview: "Overview", family: "Family", finance: "Finance", documents: "Documents", bulletin: "Visa Bulletin",
  forecast: "Interview outlook", status: "Status", cspa: "CSPA", ds260: "DS-260", interview: "Interview & arrival",
  guidance: "Guidance", notifications: "Notifications", review: "Professional review", billing: "Plan & billing",
  admin: "Admin", reviewer: "Review queue", forms: "Forms",
  disclaimer: "VisaBridge is not a government agency and does not provide legal advice. Results are informational estimates based on the sources and dates shown.",
  legalNote: "Official instructions are shown in English with a link to the source.",
};
const ur: Dict = {
  dashboard: "ڈیش بورڈ", cases: "کیسز", account: "اکاؤنٹ", signOut: "سائن آؤٹ", newCase: "نیا کیس",
  overview: "جائزہ", family: "خاندان", finance: "مالیات", documents: "دستاویزات", bulletin: "ویزا بلیٹن",
  forecast: "انٹرویو کا اندازہ", status: "اسٹیٹس", cspa: "CSPA", ds260: "DS-260", interview: "انٹرویو اور آمد",
  guidance: "رہنمائی", notifications: "اطلاعات", review: "پیشہ ورانہ جائزہ", billing: "پلان اور بلنگ",
  admin: "ایڈمن", reviewer: "جائزہ قطار", forms: "فارمز",
  disclaimer: "VisaBridge کوئی سرکاری ادارہ نہیں اور قانونی مشورہ نہیں دیتا۔ نتائج دکھائے گئے ذرائع اور تاریخوں پر مبنی معلوماتی اندازے ہیں۔",
  legalNote: "سرکاری ہدایات ماخذ کے لنک کے ساتھ انگریزی میں دکھائی جاتی ہیں۔",
};
const urLatn: Dict = {
  dashboard: "Dashboard", cases: "Cases", account: "Account", signOut: "Sign out", newCase: "Naya case",
  overview: "Jaiza", family: "Khandan", finance: "Maaliyat", documents: "Dastavezat", bulletin: "Visa Bulletin",
  forecast: "Interview ka andaza", status: "Status", cspa: "CSPA", ds260: "DS-260", interview: "Interview aur aamad",
  guidance: "Rehnumai", notifications: "Ittilaat", review: "Professional jaiza", billing: "Plan aur billing",
  admin: "Admin", reviewer: "Review queue", forms: "Forms",
  disclaimer: "VisaBridge koi sarkari idara nahin aur qanooni mashwara nahin deta. Nataij dikhaye gaye zaraye aur tareekhon par mabni maloomati andaze hain.",
  legalNote: "Sarkari hidayat source ke link ke sath English mein dikhayi jati hain.",
};
const DICTS: Record<Lang, Dict> = { en, ur, "ur-Latn": urLatn };

export function t(lang: Lang, key: string): string {
  return DICTS[lang]?.[key] ?? en[key] ?? key;
}
export function dirFor(lang: Lang): "rtl" | "ltr" {
  return lang === "ur" ? "rtl" : "ltr";
}
