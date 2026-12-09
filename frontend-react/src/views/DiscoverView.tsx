import { useState } from "react";

const TOPICS = [
  ["discoverTopicTechnology", "Technology"],
  ["discoverTopicBusiness", "Business"],
  ["discoverTopicScience", "Science"],
  ["discoverTopicRealEstate", "Real Estate"],
  ["discoverTopicEducation", "Education"],
  ["discoverTopicFinance", "Finance"],
  ["discoverTopicHealth", "Health"],
  ["discoverTopicAgriculture", "Agriculture"],
  ["discoverTopicEnvironment", "Environment"],
] as const;

const topicLabel = (t: (key: string) => string, key: string, fallback: string) => {
  const translated = t(key);
  return translated === key ? fallback : translated;
};

export function DiscoverView({
  t,
  onResearch,
}: {
  t: (key: string) => string;
  onResearch: (prompt: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("");

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const subject = query.trim();
    if (!subject) return;
    const selectedTopic = TOPICS.find(([key, fallback]) =>
      topic === topicLabel(t, key, fallback),
    );
    onResearch([
      `Research this topic: ${subject}`,
      selectedTopic ? `Focus area: ${selectedTopic[1]}.` : "",
      "Use current, verifiable sources. Compare relevant sources, cite the exact URLs for factual claims, note publication dates when available, and clearly identify gaps or conflicts instead of guessing.",
    ].filter(Boolean).join("\n\n"));
  };

  return (
    <div className="discover-view">
      <header className="discover-hero">
        <div className="discover-hero-copy">
          <span className="eyebrow">{t("discoverEyebrow")}</span>
          <h1>{t("discoverTitle")}</h1>
          <p>{t("discoverDescription")}</p>
        </div>
        <form className="discover-search" onSubmit={submit}>
          <label htmlFor="discover-query">{t("discoverSearchLabel")}</label>
          <div className="discover-search-row">
            <input
              id="discover-query"
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("discoverSearchPlaceholder")}
              required
            />
            <button type="submit" className="btn primary" disabled={!query.trim()}>
              {t("discoverResearch")}
            </button>
          </div>
          <span>{t("discoverEvidenceHint")}</span>
        </form>
      </header>

      <section className="discover-topics" aria-labelledby="discover-topics-title">
        <div>
          <span className="eyebrow">{t("discoverTopicsEyebrow")}</span>
          <h2 id="discover-topics-title">{t("discoverTopicsTitle")}</h2>
        </div>
        <div className="discover-topic-list" aria-label={t("discoverTopicsTitle")}>
          {TOPICS.map(([key, fallback]) => {
            const label = topicLabel(t, key, fallback);
            return (
            <button
              type="button"
              key={key}
              className={`discover-topic ${topic === label ? "selected" : ""}`}
              aria-pressed={topic === label}
              onClick={() => setTopic((current) => current === label ? "" : label)}
            >
              {label}
            </button>
            );
          })}
        </div>
      </section>

      <section className="discover-workspace" aria-labelledby="discover-workspace-title">
        <div className="discover-workspace-mark" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        <div>
          <span className="eyebrow">{t("discoverResearchEyebrow")}</span>
          <h2 id="discover-workspace-title">{t("discoverWorkspaceTitle")}</h2>
          <p>{t("discoverWorkspaceDescription")}</p>
          <button
            type="button"
            className="btn primary"
            onClick={() => document.getElementById("discover-query")?.focus()}
          >
            {t("discoverStartResearch")}
          </button>
        </div>
        <aside className="discover-trust-note">
          <strong>{t("discoverSourcesTitle")}</strong>
          <p>{t("discoverSourcesDescription")}</p>
        </aside>
      </section>
    </div>
  );
}
