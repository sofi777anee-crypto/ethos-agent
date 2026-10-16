export type AgenticApiCategory = "research" | "scraping" | "mcp" | "media" | "monitoring";
export type AgenticApiRisk = "low" | "medium" | "high";

export type AgenticApiCatalogEntry = {
  id: string;
  name: string;
  category: AgenticApiCategory;
  description: string;
  providerUrl: string;
  access: "mcp" | "apify";
  auth: "none" | "api_key" | "oauth";
  risk: AgenticApiRisk;
  readOnly: boolean;
  rationale: string;
};

/**
 * A deliberately small, human-reviewed discovery shortlist from
 * cporter202/agentic-ai-apis. These links are not install manifests: they are
 * discovery references only, so the agent cannot execute an unreviewed service.
 */
export const AGENTIC_API_CATALOG_LAST_REVIEWED = "2026-09-29";

export const AGENTIC_API_CATALOG: AgenticApiCatalogEntry[] = [
  {
    id: "academic-research-mcp",
    name: "Academic Research MCP",
    category: "research",
    description: "Academic research عبر arXiv وOpenAlex وCrossref وأدوات مصادر علمية.",
    providerUrl: "https://apify.com/nexgendata/academic-research-mcp-server",
    access: "mcp",
    auth: "api_key",
    risk: "low",
    readOnly: true,
    rationale: "مفيد للبحث والتحقق دون إعطاء الوكيل صلاحية تعديل بيانات خارجية.",
  },
  {
    id: "github-repository-intelligence",
    name: "GitHub Repository Intelligence",
    category: "research",
    description: "Data extraction المستودعات وREADME والتوثيق عبر GitHub API.",
    providerUrl: "https://apify.com/benthepythondev/github-repository-intelligence",
    access: "apify",
    auth: "api_key",
    risk: "low",
    readOnly: true,
    rationale: "يدعم فحص المشاريع والبحث التقني، وهو قريب من تدفق تحليل Ethos.",
  },
  {
    id: "agentic-crawler",
    name: "Agentic Crawler",
    category: "scraping",
    description: "زحف ذكي للمواقع وData extraction منظمة من وصف طبيعي.",
    providerUrl: "https://apify.com/hpix/agentic-crawler",
    access: "apify",
    auth: "api_key",
    risk: "medium",
    readOnly: true,
    rationale: "قد يوسّع البحث وجمع المصادر، مع ضرورة احترام شروط المواقع والخصوصية.",
  },
  {
    id: "google-search-results",
    name: "Google Search Results Scraper",
    category: "scraping",
    description: "إرجاع نتائج بحث منظمة مع اللغة والدولة والتاريخ والترقيم.",
    providerUrl: "https://apify.com/damilo/google-search-apify",
    access: "apify",
    auth: "api_key",
    risk: "medium",
    readOnly: true,
    rationale: "مفيد للبحث والاستطلاع، لكنه يعتمد على مزود خارجي وتكلفة لكل تشغيل.",
  },
  {
    id: "sec-edgar-intelligence",
    name: "SEC EDGAR Filings Intelligence",
    category: "research",
    description: "بيانات ملفات SEC الرسمية مع استخراج وتحليل للمستندات.",
    providerUrl: "https://apify.com/benthepythondev/sec-edgar-filings-intelligence",
    access: "apify",
    auth: "api_key",
    risk: "low",
    readOnly: true,
    rationale: "مصدر رسمي مفيد للتحليل، مع إبقاء النتائج معلوماتية وليست نصيحة مالية.",
  },
  {
    id: "reddit-scraper",
    name: "Reddit Scraper",
    category: "monitoring",
    description: "استخراج منشورات وتعليقات ومجتمعات Reddit للتحليل والمشاعر.",
    providerUrl: "https://apify.com/renzomacar/reddit-scraper",
    access: "apify",
    auth: "api_key",
    risk: "medium",
    readOnly: true,
    rationale: "مفيد لMonitoring السوق، لكنه يحتاج مراجعة شروط الاستخدام والبيانات الشخصية.",
  },
  {
    id: "ai-image-generator-mcp",
    name: "AI Image Generator MCP",
    category: "media",
    description: "توليد صور عبر عدة نماذج من خلال واجهة MCP.",
    providerUrl: "https://apify.com/szoni/apify-image-mcp",
    access: "mcp",
    auth: "api_key",
    risk: "medium",
    readOnly: false,
    rationale: "مفيد لمنشئ المواقع، لكنه يحتاج موافقة قبل الإنفاق أو استخدام أصول محمية.",
  },
  {
    id: "ai-brand-visibility",
    name: "AI Brand Visibility Tracker",
    category: "monitoring",
    description: "تتبع ظهور العلامة التجارية في إجابات محركات الذكاء الاصطناعي.",
    providerUrl: "https://apify.com/fayoussef/ai-brand-visibility-tracker",
    access: "mcp",
    auth: "api_key",
    risk: "medium",
    readOnly: true,
    rationale: "قد يضيف ميزة Monitoring SEO وظهور العلامة بعد تدقيق التكلفة والخصوصية.",
  },
  {
    id: "remotive-jobs-intelligence",
    name: "Remotive Jobs Intelligence",
    category: "research",
    description: "استخراج وظائف عن بعد مع تصنيف وفرز وفرص مناسبة.",
    providerUrl: "https://apify.com/benthepythondev/remotive-jobs-intelligence",
    access: "apify",
    auth: "api_key",
    risk: "low",
    readOnly: true,
    rationale: "مثال Low المخاطر لتدفق بحث منظم يمكن اختباره داخل الوكيل.",
  },
  {
    id: "google-news-scraper",
    name: "Google News Scraper",
    category: "monitoring",
    description: "جمع أخبار منظمة حسب الكلمات والموقع واللغة والتاريخ.",
    providerUrl: "https://apify.com/shoya/cheap-google-news-scrapper",
    access: "apify",
    auth: "api_key",
    risk: "medium",
    readOnly: true,
    rationale: "مفيد لملخصات الأخبار، مع ضرورة إظهار المصادر وعدم إعادة نشر المحتوى كاملًا.",
  },
];

export const AGENTIC_API_CATEGORY_LABELS: Record<AgenticApiCategory, string> = {
  research: "بحث وتحليل",
  scraping: "Data extraction",
  mcp: "MCP",
  media: "وسائط",
  monitoring: "Monitoring",
};

export const AGENTIC_API_RISK_LABELS: Record<AgenticApiRisk, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
};
