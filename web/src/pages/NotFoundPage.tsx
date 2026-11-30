import { Link } from "react-router-dom";
import { EmptyState } from "../components";

export function NotFoundPage() {
  return (
    <EmptyState
      title="Route not available"
      description="The requested workspace route is not part of this GAR client or requires an unimplemented backend API."
      action={
        <Link className="gar-btn gar-btn-primary" to="/runs">
          Return to Runs
        </Link>
      }
    />
  );
}
