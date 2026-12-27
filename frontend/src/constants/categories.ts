export const CATEGORIES = [
  "Tech",
  "Design",
  "Science",
  "Business",
  "Culture",
  "Health",
  "Education",
  "Finance",
  "Entertainment",
  "Fashion",
  "Politics",
  "Philosophy",
  "Economics",
  "History",
  "Biology",
  "Life Sciences",
  "Physics",
  "Maths",
  "Chemistry",
  "Self Improvement",
  "News",
  "Marketing",
  "Travel",
  "Religion",
  "Food & Cooking",
  "Literature",
] as const;

export type Category = (typeof CATEGORIES)[number];

export function isCategory(value: string): value is Category {
  return (CATEGORIES as readonly string[]).includes(value);
}

/** First letter uppercase, rest lowercase — for custom category labels. */
export function normalizeCustomCategory(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return trimmed;
  return trimmed.charAt(0).toUpperCase() + trimmed.slice(1).toLowerCase();
}

/** Resolve predefined categories exactly; normalize custom ones for display. */
export function formatCategoryDisplay(category: string): string {
  if (isCategory(category)) return category;
  const predefined = CATEGORIES.find((c) => c.toLowerCase() === category.trim().toLowerCase());
  if (predefined) return predefined;
  return normalizeCustomCategory(category);
}

/** Normalize category on submit: match predefined case-insensitively, else title-case custom. */
export function normalizeCategoryForStorage(category: string): string {
  const trimmed = category.trim();
  const predefined = CATEGORIES.find((c) => c.toLowerCase() === trimmed.toLowerCase());
  if (predefined) return predefined;
  return normalizeCustomCategory(trimmed);
}

export const CATEGORY_DESCRIPTIONS: Record<string, string> = {
  Tech: "From software engineering and AI to developer tools and startups — the blogs pushing technology forward.",
  Design: "Visual design, UX research, product thinking, and creative process — the blogs shaping how we build for people.",
  Science: "Research breakthroughs, scientific method, and the cutting edge of discovery — the blogs making science accessible.",
  Business: "Strategy, operations, leadership, and company-building — the blogs behind the world's best-run organizations.",
  Culture: "Art, society, media, and the conversations that define our moment — the blogs with something to say.",
  Health: "Medicine, wellness, mental health, and nutrition — the blogs helping readers live healthier, longer lives.",
  Education: "Teaching, learning, edtech, and pedagogy — the blogs rethinking how knowledge is shared.",
  Finance: "Markets, investing, personal finance, and fintech — the blogs that help you think clearly about money.",
  Entertainment: "Film, music, gaming, and pop culture — the blogs covering what the world watches, plays, and listens to.",
  Fashion: "Style, trends, sustainable fashion, and the industry behind the clothes — the blogs dressing the conversation.",
  Politics: "Policy, governance, geopolitics, and civic life — the blogs making sense of power and its consequences.",
  Philosophy: "Ethics, epistemology, existentialism, and big questions — the blogs that make you think differently.",
  Economics: "Macro trends, behavioral economics, trade, and policy — the blogs decoding how economies really work.",
  History: "The past illuminating the present — the blogs uncovering the stories, people, and events that shaped our world.",
  Biology: "Genetics, ecology, evolution, and the science of life — the blogs exploring the living world.",
  "Life Sciences": "Biotech, pharmaceuticals, and interdisciplinary life science research — the blogs at the frontier of human health.",
  Physics: "Quantum mechanics, cosmology, and the fundamental laws of nature — the blogs explaining the universe.",
  Maths: "Pure and applied mathematics, statistics, and problem-solving — the blogs that find beauty in numbers.",
  Chemistry: "Molecular science, materials, and chemical innovation — the blogs breaking down matter itself.",
  "Self Improvement": "Productivity, habits, mindset, and personal growth — the blogs helping readers become their best selves.",
  News: "Current events, journalism, and media analysis — the blogs keeping readers informed and thinking critically.",
  Marketing: "Growth, SEO, content strategy, branding, and advertising: the blogs teaching how products find their audience.",
  Travel: "Destinations, trip planning, slow travel, and life on the road: the blogs that make the world feel within reach.",
  Religion: "Faith, theology, spirituality, and religious history: the blogs exploring belief and the traditions behind it.",
  "Food & Cooking": "Recipes, home cooking, restaurants, and food culture: the blogs that make readers hungry to try something new.",
  Literature: "Books, fiction, poetry, criticism, and the craft of writing: the blogs for readers and writers alike.",
};

export const CATEGORY_COLORS: Record<string, string> = {
  Tech: "bg-blue-50 text-blue-700 border-blue-200",
  Design: "bg-violet-50 text-violet-700 border-violet-200",
  Science: "bg-emerald-50 text-emerald-700 border-emerald-200",
  Business: "bg-amber-50 text-amber-700 border-amber-200",
  Culture: "bg-pink-50 text-pink-700 border-pink-200",
  Health: "bg-green-50 text-green-700 border-green-200",
  Education: "bg-indigo-50 text-indigo-700 border-indigo-200",
  Finance: "bg-yellow-50 text-yellow-700 border-yellow-200",
  Entertainment: "bg-red-50 text-red-700 border-red-200",
  Fashion: "bg-fuchsia-50 text-fuchsia-700 border-fuchsia-200",
  Politics: "bg-slate-50 text-slate-700 border-slate-200",
  Philosophy: "bg-stone-50 text-stone-700 border-stone-200",
  Economics: "bg-orange-50 text-orange-700 border-orange-200",
  History: "bg-amber-50 text-amber-700 border-amber-200",
  Biology: "bg-lime-50 text-lime-700 border-lime-200",
  "Life Sciences": "bg-teal-50 text-teal-700 border-teal-200",
  Physics: "bg-sky-50 text-sky-700 border-sky-200",
  Maths: "bg-cyan-50 text-cyan-700 border-cyan-200",
  Chemistry: "bg-purple-50 text-purple-700 border-purple-200",
  "Self Improvement": "bg-rose-50 text-rose-700 border-rose-200",
  News: "bg-gray-50 text-gray-700 border-gray-200",
  Marketing: "bg-rose-100 text-rose-800 border-rose-300",
  Travel: "bg-sky-100 text-sky-800 border-sky-300",
  Religion: "bg-indigo-100 text-indigo-800 border-indigo-300",
  "Food & Cooking": "bg-orange-100 text-orange-800 border-orange-300",
  Literature: "bg-emerald-100 text-emerald-800 border-emerald-300",
};
