import { ROUTE_TEXT_DARK } from "../api";
export default function Bullet({ route, color, size = 22 }: { route: string; color: string; size?: number }) {
  return <span className={`bullet ${ROUTE_TEXT_DARK.has(route) ? "dark" : ""}`}
    style={{ background: color, width: size, height: size, fontSize: size * 0.55 }}>{route}</span>;
}
