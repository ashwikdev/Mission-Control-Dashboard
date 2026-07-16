import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ActionPresenceIndicator } from "./ActionPresenceIndicator";

describe("ActionPresenceIndicator", () => {
  it("exposes presence through text rather than color alone", () => {
    render(
      <ActionPresenceIndicator
        shortLabel="P"
        label="Preventive Action"
        present={false}
      />,
    );
    expect(screen.getByLabelText("Preventive Action missing")).toHaveTextContent("Missing");
  });
});
