import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Super-Fast AI Agent",
  description: "Your self-hosted AI creative and coding agent"
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
