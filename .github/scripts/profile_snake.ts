import { mkdir, writeFile } from "node:fs/promises";
import { getGithubUserContribution } from "@snk/github-user-contribution";
import { getBestRoute } from "@snk/solver/getBestRoute";
import { getPathToPose } from "@snk/solver/getPathToPose";
import { createSvg } from "@snk/svg-creator";
import { snake4 } from "@snk/types/__fixtures__/snake";
import { cellsToGrid } from "generate-snake-animation/cellsToGrid";
import { parseEntry } from "generate-snake-animation/outputsOptions";

const accounts = ["xiaodaitaishuai1", "sjianji"];
const calendars = await Promise.all(accounts.map(async (account) => {
  const days = await getGithubUserContribution(account, { githubToken: process.env.GH_TOKEN! });
  console.log(account, days.reduce((total, day) => total + day.count, 0), "contributions");
  return days;
}));

const counts = new Map<string, number>();
for (const days of calendars) {
  for (const day of days) {
    counts.set(day.date, (counts.get(day.date) ?? 0) + day.count);
  }
}

// Use four intensities based on the combined daily totals.
const peak = Math.max(1, ...counts.values());
const cells = calendars[0].map(day => {
  const count = counts.get(day.date)!;
  return { ...day, count, level: Math.ceil(4 * count / peak) };
});
const grid = cellsToGrid(cells);
const route = getBestRoute(grid, snake4)!;
route.push(...getPathToPose(route[route.length - 1], snake4)!);
console.log(cells.filter(day => day.count > 0).length, "active days");

await mkdir("dist", { recursive: true });
for (const output of [
  "dist/snake.svg?palette=github-light&color_snake=%237C3AED",
  "dist/snake-dark.svg?palette=github-dark&color_snake=%23C084FC",
]) {
  const { filename, drawOptions, animationOptions } = parseEntry(output)!;
  await writeFile(filename, createSvg(grid, cells, route, drawOptions, animationOptions));
}
