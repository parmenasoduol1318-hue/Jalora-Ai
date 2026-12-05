import { DeviceAccessPanel } from "../components/DeviceAccessPanel";
import { LocalAppControlPanel } from "../components/LocalAppControlPanel";

export function DevicesView({
  t,
  onToast,
}: {
  t: (key: string) => string;
  onToast: (message: string, error?: boolean) => void;
}) {
  return (
    <>
      <div className="view-header">
        <h2>{t("devicesAccess")}</h2>
        <p>Review this Jalora computer and separately authorized devices.</p>
      </div>

      <section className="device-connection-guide" aria-labelledby="device-connection-title">
        <h3 id="device-connection-title">Know which device Jalora can access</h3>
        <div className="device-connection-guide-grid">
          <div className="device-connection-guide-card">
            <strong>This Jalora computer</strong>
            <p>
              Windows app controls run on the computer hosting Jalora&apos;s backend,
              not necessarily the device displaying this page.
            </p>
          </div>
          <div className="device-connection-guide-card">
            <strong>Browser companion</strong>
            <p>
              Opens approved public links in that browser. Browser JavaScript
              cannot inspect or control native Android apps.
            </p>
          </div>
          <div className="device-connection-guide-card">
            <strong>Authorized Android phone</strong>
            <p>
              Requires the installed Companion and one-time Accessibility
              permission. Once authorized, Jalora web selects a phone with a
              recent command poll; Android may still pause background work.
              The Companion foreground notification keeps the connection
              status visible when Android requires persistent execution.
            </p>
          </div>
        </div>
      </section>

      <LocalAppControlPanel onToast={onToast} />
      <DeviceAccessPanel onToast={onToast} />
    </>
  );
}
