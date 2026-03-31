import { readFileSync } from "node:fs";
import { join } from "node:path";

const LOGO_PATH = join(process.cwd(), "public", "logo-button.svg");

function loadBrandLogoMarkup() {
  const raw = readFileSync(LOGO_PATH, "utf8");

  return raw
    .replace(/\s(width|height)="[^"]*"/g, "")
    .replace(/fill="(?:white|black)"/gi, 'fill="currentColor"')
    .replace(
      "<svg",
      '<svg class="nav-brand__logo" aria-hidden="true" focusable="false"',
    );
}

const brandLogoMarkup = loadBrandLogoMarkup();

export function NavBrandLogo() {
  return (
    <span
      className="nav-brand__logo-shell"
      dangerouslySetInnerHTML={{ __html: brandLogoMarkup }}
    />
  );
}
