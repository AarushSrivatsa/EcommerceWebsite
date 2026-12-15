import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Stillroom — AI Video Studio",
  description: "An agentic studio for researching, directing, generating and editing videos.",
};

export default function RootLayout({children}:{children:React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}
