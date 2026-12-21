import { InsightsView } from "@/components/insights-view";

export default function AlternativesPage() {
  return (
    <InsightsView
      title="Smarter alternatives"
      subtitle="Keep what you love, spend less where you can: cheaper plans, overlapping services and downgrade options."
      kinds={["cheaper_alternative", "overlap", "low_value"]}
      emptyBody="No alternatives to suggest yet. Alternatives appear for well-known services, overlapping subscriptions and low-use plans."
    />
  );
}
