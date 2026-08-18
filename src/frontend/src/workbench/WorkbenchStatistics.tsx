import { adaptProfile } from "../adapters/profileAdapter";
import { tr } from "../locale";
import { useWorkbench } from "./WorkbenchProvider";
import {
  Collapsible,
  ErrorMessage,
  Metric,
  OverviewTabs,
  PageIntro,
  Table,
  VariantComparisonPanel,
  VariantTable,
} from "./WorkbenchUi";

export function StatisticsScreen() {
  const { activeLog, profile, profileStatus, profileError, retryProfile, variants, variantsStatus, variantsError, retryVariants, setScreen } = useWorkbench();
  const uiProfile = adaptProfile(profile, activeLog);
  const calculatedKpis = profile?.domain_kpis ?? [];

  if (profileStatus === "loading") return <section className="panel">{tr("Loading statistics…", "Kennzahlen werden geladen…")}</section>;
  if (profileError) return <ErrorMessage message={profileError} onRetry={retryProfile} />;
  if (!uiProfile) return <section className="panel">{tr("Add a work file to view statistics.", "Fügen Sie eine Arbeitsdatei hinzu, um Kennzahlen anzuzeigen.")}</section>;

  return (
    <div className="screen-grid">
      <div>
        <PageIntro title={tr("Advanced process analysis", "Erweiterte Prozessanalyse")} description={tr("Review detailed process measures and execution paths.", "Prüfen Sie detaillierte Prozesskennzahlen und Ablaufpfade.")} />
        <OverviewTabs active="statistics" onChange={setScreen} />
      </div>
      <section className="panel kpi-grid">
        <Metric className="primary-kpi" label={tr("Items", "Vorgänge")} value={uiProfile.caseCount} />
        <Metric className="primary-kpi" label="Events" value={uiProfile.eventCount} />
        <Metric className="primary-kpi" label={tr("Activities", "Aktivitäten")} value={uiProfile.activityCount} />
        <Metric className="primary-kpi time-range-kpi" label={tr("Time range", "Zeitraum")} value={uiProfile.timeRange} />
        <Metric className="primary-kpi" label={tr("Avg duration", "Ø Dauer")} value={uiProfile.averageDuration} />
        <Metric className="primary-kpi" label={tr("Median duration", "Median-Dauer")} value={uiProfile.medianDuration} />
      </section>
      {calculatedKpis.length > 0 && (
        <section className="panel domain-kpi-panel">
          <h3>{"\u2605"} {tr("Agent-suggested domain KPIs", "Vom Agenten vorgeschlagene Domänen-KPIs")}</h3>
          <p className="muted">{tr("Calculated when the current work file has enough matching evidence. Hover a card to see the calculation reference.", "Wird berechnet, wenn die aktuelle Arbeitsdatei genügend passende Nachweise enthält. Bewegen Sie den Mauszeiger über eine Karte, um die Berechnungsgrundlage zu sehen.")}</p>
          <div className="domain-kpi-grid">
            {calculatedKpis.map((kpi) => (
              <article className="domain-kpi-card" key={kpi.label}>
                <span>{"\u2605"} {kpi.label}</span>
                <strong>{kpi.value}</strong>
                <div className="domain-kpi-tooltip"><strong>{tr("Reference", "Referenz")}</strong><p>{kpi.reference}</p></div>
              </article>
            ))}
          </div>
        </section>
      )}
      <Collapsible title={tr("Top activities", "Häufigste Aktivitäten")} open>
        <Table title="" columns={[tr("Activity", "Aktivität"), "Events"]} rows={uiProfile.topActivities.slice(0, 5)} />
      </Collapsible>
      {variantsError && <ErrorMessage message={variantsError} onRetry={retryVariants} />}
      <Collapsible title={tr("Variants", "Varianten")}>
        {variantsStatus === "loading" ? <section className="panel">{tr("Loading variants…", "Varianten werden geladen…")}</section> : variants ? <VariantTable variants={variants} limit={5} /> : <Table title="" columns={[tr("Sequence", "Sequenz"), tr("Items", "Vorgänge")]} rows={uiProfile.topVariants.slice(0, 5)} />}
      </Collapsible>
      <Collapsible title={tr("Compare variants", "Varianten vergleichen")}><VariantComparisonPanel logId={activeLog?.log_id ?? null} variants={variants} /></Collapsible>
      <Collapsible title={tr("Bottleneck candidates", "Engpasskandidaten")}><Table title="" columns={[tr("Transition", "Übergang"), tr("Avg waiting", "Ø Wartezeit")]} rows={uiProfile.bottlenecks.slice(0, 5)} /></Collapsible>
    </div>
  );
}
