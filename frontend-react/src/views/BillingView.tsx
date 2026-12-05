import { useEffect, useState } from "react";
import { api } from "../lib/api";

type Props = {
  t: (key: string) => string;
  onToast: (message: string, error?: boolean) => void;
};

interface Plan {
  code: "free" | "professional" | "enterprise";
  name: string;
  description: string;
  monthly_price_minor: number;
  currency: string;
  entitlements: Record<string, unknown>;
}

export function BillingView({ t, onToast }: Props) {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [subscription, setSubscription] = useState<{ plan_code: string; status: string } | null>(null);
  const [usage, setUsage] = useState<Array<{ metric: string; units: number }>>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [plansResult, subscriptionResult, usageResult] = await Promise.all([
        api<{ plans: Plan[] }>("/api/billing/plans"),
        api<{ subscription: { plan_code: string; status: string } }>("/api/billing/subscription"),
        api<{ usage: Array<{ metric: string; units: number }> }>("/api/billing/usage"),
      ]);
      setPlans(plansResult.plans || []);
      setSubscription(subscriptionResult.subscription);
      setUsage(usageResult.usage || []);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  const activate = async (plan_code: Plan["code"]) => {
    try {
      await api("/api/billing/subscription/sandbox", {
        method: "POST",
        body: { plan_code },
      });
      onToast("Sandbox plan updated");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div>
        <h2 style={{ margin: 0 }}>{t("billingTitle")}</h2>
        <p style={{ color: "var(--text-dim)", marginTop: 6 }}>
          Staged commercial plans and usage metering. Live charges are disabled.
        </p>
      </div>

      {loading ? (
        <p style={{ color: "var(--text-dim)" }}>Loading plans...</p>
      ) : (
        <>
          <div style={{ fontSize: 13, color: "var(--text-dim)" }}>
            Current sandbox plan: <strong>{subscription?.plan_code || "free"}</strong> ({subscription?.status || "sandbox"})
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 12 }}>
            {plans.map((plan) => (
              <div key={plan.code} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                <h3 style={{ marginTop: 0 }}>{plan.name}</h3>
                <p style={{ color: "var(--text-dim)", minHeight: 44 }}>{plan.description}</p>
                <div style={{ marginBottom: 10 }}>
                  {plan.currency} {(plan.monthly_price_minor / 100).toLocaleString()} / month
                </div>
                <button
                  className="btn primary"
                  disabled={subscription?.plan_code === plan.code}
                  onClick={() => void activate(plan.code)}
                >
                  {subscription?.plan_code === plan.code ? "Active sandbox" : "Select sandbox"}
                </button>
              </div>
            ))}
          </div>
          {usage.length > 0 && (
            <div>
              <h3>Usage</h3>
              {usage.map((item) => (
                <div key={item.metric} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                  <strong>{item.metric}</strong>: {item.units}
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
