import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { renderAt } from "./render";
import { server, url } from "./server";

describe("application shell", () => {
  it("shows versions reported by the backend", async () => {
    renderAt("/");

    expect(await screen.findByText("API connected")).toBeInTheDocument();
    expect(screen.getByText("0.0.0-test")).toBeInTheDocument();
  });

  it("shows the server's error message and request id", async () => {
    server.use(
      http.get(url("/api/health"), () =>
        HttpResponse.json(
          { error: { code: "INTERNAL_ERROR", message: "Something went wrong on the server.", details: [] }, request_id: "abc123" },
          { status: 500 },
        ),
      ),
    );
    renderAt("/");

    expect(await screen.findByRole("alert", {}, { timeout: 5000 })).toHaveTextContent("abc123");
    expect(screen.getByText("API offline")).toBeInTheDocument();
  });

  it("lists all seven sections", () => {
    renderAt("/");

    expect(screen.getByRole("navigation", { name: "Primary" }).querySelectorAll("a")).toHaveLength(7);
  });

  it.each(["/visual", "/compare"])("asks for data before working on %s", async (path) => {
    renderAt(path);

    expect(await screen.findByText("Load a dataset first")).toBeInTheDocument();
  });

  it("asks for data before offering algorithms", async () => {
    renderAt("/algorithms");

    expect(await screen.findByText("Load a dataset first")).toBeInTheDocument();
  });
});
