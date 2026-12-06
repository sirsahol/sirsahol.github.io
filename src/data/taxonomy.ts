// taxonomy.ts — Forward-compatible data adapter for the auto-fed records.
//
// Resolution order for a project's domain (first match wins):
//   1. record.domain  (when the SOT export eventually emits it — the "once and for all" upgrade)
//   2. slug -> domain override map (today's site-side taxonomy)
//   3. "other" bucket (any future/unmapped record, so nothing silently disappears)
//
// Counts, titles, summaries and the first verified claim are ALL derived from
// records-summary.json — no hardcoded numbers.

import recordsSummary from "./records-summary.json";

export type DomainId =
  | "edge-ml"
  | "infrastructure"
  | "web-apps"
  | "tooling"
  | "agent-ops"
  | "other";

export interface Project {
  slug: string;
  name: string;
  summary: string;
  domain: DomainId;
  relationship: string;
  maturity: string;
  firstClaim: string;
}

interface DomainMeta {
  label: string;
  shortLabel: string;
  order: number;
  /** Editorial one-liner used for the home "chapter" lede. */
  chapter: string;
  /** Slugs to feature in the home chapter (in order); falls back to first projects. */
  flagship: string[];
  /** Hero illustration slug (public/images/chapters/<slug>-{light,dark}.webp). */
  image: string;
  /** Per-chapter accent wash colour (used for section tints + rules). */
  accent: string;
  /** Lighter accent variant tuned for dark paper (WCAG AA-large on #14110d). */
  accentDark: string;
}

export const DOMAIN_META: Record<DomainId, DomainMeta> = {
  "edge-ml": {
    label: "Edge ML & On-Device Intelligence",
    shortLabel: "Edge ML",
    order: 1,
    chapter:
      "Quantization runtimes and local inference on Apple Silicon unified memory — models that run on the machine in front of you.",
    flagship: ["mlx-foundry", "silicon-grounder"],
    image: "edge-ml",
    accent: "#3f5c9a",
    accentDark: "#7d99cf",
  },
  infrastructure: {
    label: "Distributed Infrastructure & Control Planes",
    shortLabel: "Infrastructure",
    order: 2,
    chapter:
      "Zero-host-port enclaves, private device meshes, and edge relays — infrastructure that stays quiet and hardened.",
    flagship: ["platform-core", "device-mesh"],
    image: "infrastructure",
    accent: "#9a6a2e",
    accentDark: "#c99a55",
  },
  "web-apps": {
    label: "Web Applications & Deployed Platforms",
    shortLabel: "Web Platforms",
    order: 3,
    chapter:
      "Production web platforms shipped end to end — commerce, healthcare, civic and streaming surfaces in active use.",
    flagship: ["faceshift", "queenathmotes-webapp"],
    image: "web-apps",
    accent: "#556b4a",
    accentDark: "#8fa77f",
  },
  tooling: {
    label: "Workstation & Developer Tooling",
    shortLabel: "Tooling",
    order: 4,
    chapter: "Local-first developer tools, orchestration daemons, and workstation utilities.",
    flagship: [],
    image: "",
    accent: "#2f6289",
    accentDark: "#a3c3e2",
  },
  "agent-ops": {
    label: "Agent Operations & Automation",
    shortLabel: "Agent Ops",
    order: 5,
    chapter: "Multi-agent operations hubs, automation planes, and autonomous pipelines.",
    flagship: [],
    image: "",
    accent: "#2f6289",
    accentDark: "#a3c3e2",
  },
  other: {
    label: "Other Systems",
    shortLabel: "Other",
    order: 99,
    chapter: "Additional verified systems.",
    flagship: [],
    image: "",
    accent: "#2f6289",
    accentDark: "#a3c3e2",
  },
};

// Slugs the home page may reference that don't map 1:1 to a published slug.
const FLAGSHIP_SLUG_ALIASES: Record<string, string> = {
  "athmotes.com": "queenathmotes-webapp",
};

// Site-side fallback taxonomy (used only when the SOT record has no `domain`).
const SLUG_DOMAIN_OVERRIDES: Record<string, DomainId> = {
  // Edge ML
  "mlx-foundry": "edge-ml",
  "silicon-grounder": "edge-ml",
  "ai-benchmark-tracker": "edge-ml",
  "cloud-image-pipeline": "edge-ml",
  // Infrastructure
  "platform-core": "infrastructure",
  "device-mesh": "infrastructure",
  "skills-mesh": "infrastructure",
  "cts-router": "infrastructure",
  "social-feedback-engine": "infrastructure",
  // Web apps
  faceshift: "web-apps",
  "cts-website": "web-apps",
  "queenathmotes-webapp": "web-apps",
  "podium-empire": "web-apps",
  "accessphs-webapp": "web-apps",
  zynox: "web-apps",
  "tyfpac-website": "web-apps",
};

const VALID_DOMAINS = new Set<DomainId>([
  "edge-ml",
  "infrastructure",
  "web-apps",
  "tooling",
  "agent-ops",
  "other",
]);

function slugFromFile(file: string): string {
  return file.replace(".cgd.md", "");
}

function splitTitle(rawTitle: string): { name: string; summary: string } {
  if (rawTitle.includes(":")) {
    const [name, ...rest] = rawTitle.split(":");
    return { name: name.trim(), summary: rest.join(":").trim() };
  }
  return { name: rawTitle.trim(), summary: "" };
}

export function resolveDomain(raw: any): DomainId {
  const sotDomain = typeof raw?.domain === "string" ? raw.domain.trim() : "";
  if (sotDomain && VALID_DOMAINS.has(sotDomain as DomainId)) {
    return sotDomain as DomainId;
  }
  const slug = slugFromFile(raw?.file ?? "");
  return SLUG_DOMAIN_OVERRIDES[slug] ?? "other";
}

function normalize(raw: any): Project {
  const slug = slugFromFile(raw?.file ?? "");
  const { name, summary } = splitTitle(raw?.title ?? slug);
  const attr = raw?.attribution ?? {};
  const claims = raw?.verified_claims ?? [];
  return {
    slug,
    name,
    summary,
    domain: resolveDomain(raw),
    relationship: attr.relationship ?? "",
    maturity: attr.maturity ?? "",
    firstClaim: claims[0]?.value ?? "",
  };
}

export function getAllProjects(): Project[] {
  return (recordsSummary.projects ?? []).map(normalize);
}

export interface DomainGroup {
  id: DomainId;
  meta: DomainMeta;
  projects: Project[];
  count: number;
}

/** Group projects by domain, ordered; only domains with >=1 project are returned. */
export function getDomainGroups(): DomainGroup[] {
  const all = getAllProjects();
  const byDomain = new Map<DomainId, Project[]>();
  for (const p of all) {
    if (!byDomain.has(p.domain)) byDomain.set(p.domain, []);
    byDomain.get(p.domain)!.push(p);
  }
  return [...byDomain.entries()]
    .map(([id, projects]) => ({
      id,
      meta: DOMAIN_META[id],
      projects: projects.sort((a, b) => a.name.localeCompare(b.name)),
      count: projects.length,
    }))
    .sort((a, b) => a.meta.order - b.meta.order);
}

export interface Chapter {
  id: DomainId;
  meta: DomainMeta;
  count: number;
  flagship: Project[];
}

/** The three primary editorial chapters for the home page. */
export function getChapters(): Chapter[] {
  const groups = getDomainGroups().filter(
    (g) => g.id === "edge-ml" || g.id === "infrastructure" || g.id === "web-apps"
  );
  return groups.map((g) => {
    const featured: Project[] = [];
    for (const rawSlug of g.meta.flagship) {
      const slug = FLAGSHIP_SLUG_ALIASES[rawSlug] ?? rawSlug;
      const match = g.projects.find((p) => p.slug === slug);
      if (match && !featured.includes(match)) featured.push(match);
    }
    // Fallback: if no curated flagships resolved, take the first two projects.
    const flagship = featured.length > 0 ? featured.slice(0, 2) : g.projects.slice(0, 2);
    return { id: g.id, meta: g.meta, count: g.count, flagship };
  });
}

export const TOTAL_SYSTEMS = (recordsSummary.projects ?? []).length;
