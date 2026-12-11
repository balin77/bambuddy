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

const base = {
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


// Banner counts per model and Resume of a model with a space.
const items = [
  { ...base, id: 1, target_model: "P1S", waiting_reason: "The last print failed on every free matching printer" },
  {
    ...base,
    id: 2,
    target_model: "H2D Pro",
    waiting_reason:
      "H2D Pro: Last print failed: H 1 | Busy: H 2; P1S: Last print failed: P2 | Offline: P3 · priority in 2 h",
  },
  { ...base, id: 3, target_model: "P1S", waiting_reason: "Busy: P1, P2" },
];

describe("QueuePage gate banner", () => {
  it("counts each model once per job and resumes the spaced model name", async () => {
    let resumed: string | null = null;
    server.use(
      http.get("/api/v1/queue/", () => HttpResponse.json(items)),
      http.post("/api/v1/queue/model/:model/resume", ({ params }) => {
        resumed = params.model as string;
        return HttpResponse.json({ acknowledged: 1, printers: 1 });
      }),
    );
    const user = userEvent.setup();
    render(<QueuePage />);
    await screen.findAllByRole("button", { name: /resume after failure/i });
    const text = document.body.textContent ?? "";
    expect(text).toContain("Jobs for any H2D Pro wait (1)");
    expect(text).toContain("Jobs for any P1S wait (2)");
    // Banners are sorted by model: H2D Pro (1 job), P1S (2 jobs).
    const buttons = screen.getAllByRole("button", { name: /resume after failure/i });
    expect(buttons).toHaveLength(2);
    await user.click(buttons[0]);
    const confirms = await screen.findAllByRole("button", { name: /resume after failure/i });
    await user.click(confirms[confirms.length - 1]);
    await waitFor(() => expect(resumed).not.toBeNull());
    expect(resumed).toBe("H2D Pro");
  });
});
