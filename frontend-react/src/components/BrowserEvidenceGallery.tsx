import { useCallback, useEffect, useState } from "react";
import { api, authenticatedFetch } from "../lib/api";

type BrowserEvidenceItem = {
  id: string;
  kind: string;
  source_url: string;
  page_title: string;
  artifact_url: string | null;
  extracted_text: string;
  extracted_data: Record<string, unknown> | null;
  status: string;
  created_at: string;
  task_goal: string;
  task_status: string;
};

function EvidenceScreenshot({ url, title }: { url: string; title: string }) {
  const [objectUrl, setObjectUrl] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    let createdUrl = "";
    void authenticatedFetch(url).then(async (response) => {
      if (!response.ok) throw new Error(`Screenshot request failed (${response.status}).`);
      const blob = await response.blob();
      if (!active) return;
      createdUrl = URL.createObjectURL(blob);
      setObjectUrl(createdUrl);
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : String(reason));
    });
    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [url]);

  if (error) return <div className="notice warn">{error}</div>;
  if (!objectUrl) return <div className="notice">Loading screenshot…</div>;
  return <img className="browser-evidence-image" src={objectUrl} alt={title} />;
}

export function BrowserEvidenceGallery({
  onToast,
}: {
  onToast: (message: string, isError?: boolean) => void;
}) {
  const [items, setItems] = useState<BrowserEvidenceItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [deleting, setDeleting] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setItems(await api<BrowserEvidenceItem[]>("/api/browser/evidence"));
    } catch (reason) {
      onToast(reason instanceof Error ? reason.message : String(reason), true);
    } finally {
      setLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    void load();
  }, [load]);

  const remove = async (item: BrowserEvidenceItem) => {
    if (!window.confirm("Delete this browser evidence and its screenshot file?")) return;
    setDeleting(item.id);
    try {
      await api(`/api/browser/evidence/${encodeURIComponent(item.id)}`, {
        method: "DELETE",
      });
      setItems((current) => current.filter((entry) => entry.id !== item.id));
      onToast("Browser evidence deleted.");
    } catch (reason) {
      onToast(reason instanceof Error ? reason.message : String(reason), true);
    } finally {
      setDeleting("");
    }
  };

  return (
    <div className="panel browser-evidence-panel">
      <div className="row gap browser-evidence-heading">
        <div>
          <h3>Browser evidence</h3>
          <p className="muted small">
            Owner-only screenshots and extracted page details, with source and task status.
          </p>
        </div>
        <button type="button" className="btn" onClick={() => void load()} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>
      {loading && items.length === 0 ? (
        <div className="notice">Loading saved browser evidence…</div>
      ) : items.length === 0 ? (
        <div className="notice">No browser evidence has been saved yet.</div>
      ) : (
        <div className="browser-evidence-grid">
          {items.map((item) => (
            <article className="browser-evidence-card" key={item.id}>
              <div className="browser-evidence-meta">
                <strong>{item.page_title || item.kind.replace(/_/g, " ")}</strong>
                <span>{new Date(item.created_at).toLocaleString()}</span>
                <span>
                  {item.task_goal
                    ? `${item.task_status}: ${item.task_goal}`
                    : `Task status: ${item.task_status}`}
                </span>
              </div>
              <div className="row gap browser-evidence-source">
                <a href={item.source_url} target="_blank" rel="noreferrer">
                  {item.source_url || "Source URL unavailable"}
                </a>
                <span className="badge">{item.status}</span>
              </div>
              {item.artifact_url && (
                <details>
                  <summary>View genuine screenshot</summary>
                  <EvidenceScreenshot
                    url={item.artifact_url}
                    title={item.page_title || "Browser screenshot"}
                  />
                </details>
              )}
              {item.extracted_text && (
                <details>
                  <summary>Extracted page text</summary>
                  <pre className="browser-evidence-text">{item.extracted_text}</pre>
                </details>
              )}
              {item.extracted_data && Object.keys(item.extracted_data).length > 0 && (
                <details>
                  <summary>Extracted structured information</summary>
                  <pre className="browser-evidence-text">
                    {JSON.stringify(item.extracted_data, null, 2)}
                  </pre>
                </details>
              )}
              <button
                type="button"
                className="btn danger small"
                disabled={deleting === item.id}
                onClick={() => void remove(item)}
              >
                {deleting === item.id ? "Deleting…" : "Delete evidence"}
              </button>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
