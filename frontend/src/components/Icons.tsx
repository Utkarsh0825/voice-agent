import { Accessibility, AlertTriangle, ArrowUpDown, Baby, Bandage, Briefcase, Building, Clock, Construction, CreditCard, Dog, DoorClosed,
  Droplets, Eye, FileText, Flame, HeartPulse, Home, Languages, MessageCircle, Package, Plane, Route, Shield, Smartphone, User,
  Wind } from "lucide-react";

const MAP: Record<string, any> = { phone: Smartphone, child: Baby, medical: Bandage, fire: Flame, package: Package, clock: Clock,
  alert: AlertTriangle, wheelchair: Accessibility, elevator: ArrowUpDown, card: CreditCard, route: Route, senior: User,
  bag: Briefcase, shield: Shield, construction: Construction, language: Languages, eye: Eye, dog: Dog, gate: DoorClosed,
  heart: HeartPulse, home: Home, smoke: Wind, plane: Plane, water: Droplets, doc: FileText, station: Building };

export function ScIcon({ name, size = 18 }: { name: string; size?: number }) {
  const I = MAP[name] || MessageCircle;
  return <I size={size} strokeWidth={1.8} />;
}
