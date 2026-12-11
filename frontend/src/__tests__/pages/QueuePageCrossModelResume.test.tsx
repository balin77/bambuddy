/**
 * A job with model alternatives (#671) names the model whose free printer
 * failed its last print in front of the "Last print failed: " clause; Resume
 * clears that model's gate, not the job's own target model.
 */
import { describe, it, expect } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { render } from "../utils";
import { QueuePage } from "../../pages/QueuePage";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";

const item = {
  id: 1,
  printer_id: null,
  archive_id: 1,
  position: 1,
  status: "pending",
  scheduled_time: null,
  require_previous_success: true,
  auto_off_after: false,
  manual_start: false,
  ams_mapping: null,
  plate_id: null,
  bed_levelling: "on",
  flow_cali: "off",
  vibration_cali: true,
  layer_inspect: false,
  timelapse: false,
  use_ams: true,
  started_at: null,
  completed_at: null,
  error_message: null,
  created_at: "2024-01-01T00:00:00Z",
  archive_name: "Test Print 1",
  archive_thumbnail: "/thumb1.png",
  printer_name: null,
  print_time_seconds: 3600,
  target_model: "X1C",
  // As _collapse_waiting_reasons writes it: X1C waits for a spool, P1S's
  // only free printer P2 failed its last print.
  waiting_reason:
    "X1C: Waiting for filament: X1 (needs more filament); P1S: Last print failed: P2",
};

describe('QueuePage: cross-model "Last print failed" clause', () => {
  it("Resume clears the gate of the model whose printer failed (P1S), not X1C", async () => {
    let resumed: string | null = null;
    server.use(
      http.get("/api/v1/queue/", () => HttpResponse.json([item])),
      http.post("/api/v1/queue/model/:model/resume", ({ params }) => {
        resumed = params.model as string;
        return HttpResponse.json({ acknowledged: 0, printers: 1 });
      }),
    );
    const user = userEvent.setup();
    render(<QueuePage />);

    await user.click(
      await screen.findByRole("button", { name: /resume after failure/i }),
    );
    await waitFor(() =>
      expect(
        screen.getAllByRole("button", { name: /resume after failure/i }),
      ).toHaveLength(2),
    );
    await user.click(
      screen.getAllByRole("button", { name: /resume after failure/i })[1],
    );

    await waitFor(() => expect(resumed).not.toBeNull());
    expect(resumed).toBe("P1S");
  });
});
