import { ScrollReveal } from "./ScrollReveal";
import { StickyScrollStage } from "./StickyScrollStage";

const SCENES = [
  ["scrollSceneIntentTitle", "scrollSceneIntentDescription"],
  ["scrollSceneContextTitle", "scrollSceneContextDescription"],
  ["scrollScenePlanTitle", "scrollScenePlanDescription"],
  ["scrollSceneCreateTitle", "scrollSceneCreateDescription"],
  ["scrollSceneActTitle", "scrollSceneActDescription"],
  ["scrollSceneVerifyTitle", "scrollSceneVerifyDescription"],
  ["scrollSceneCollaborateTitle", "scrollSceneCollaborateDescription"],
  ["scrollSceneContinueTitle", "scrollSceneContinueDescription"],
] as const;

export function JaloraScrollExperience({
  t,
  onCreateProject,
}: {
  t: (key: string) => string;
  onCreateProject: () => void;
}) {
  return (
    <StickyScrollStage
      className="jalora-journey-stage"
      eyebrow={t("scrollJourneyEyebrow")}
      title={t("scrollJourneyTitle")}
    >
      <div className="jalora-journey-scenes" role="list" aria-label={t("scrollJourneyTitle")}>
        {SCENES.map(([titleKey, descriptionKey], index) => (
          <ScrollReveal
            key={titleKey}
            className="jalora-journey-scene"
            delayMs={Math.min(index * 35, 245)}
            threshold={0.08}
          >
            <article role="listitem">
              <span className="jalora-scene-number" aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              <div className="jalora-scene-copy">
                <h3>{t(titleKey)}</h3>
                <p>{t(descriptionKey)}</p>
              </div>
              <span
                className={`jalora-scene-symbol jalora-scene-symbol-${index + 1}`}
                aria-hidden="true"
              />
            </article>
          </ScrollReveal>
        ))}
      </div>
      <div className="jalora-journey-cta">
        <p>{t("scrollJourneyCtaDescription")}</p>
        <button className="btn primary" type="button" onClick={onCreateProject}>
          {t("scrollJourneyCta")}
        </button>
      </div>
    </StickyScrollStage>
  );
}
