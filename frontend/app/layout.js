export const metadata = { title: "Document Intelligence" };
export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", margin: 0, background: "#f5f6f8", color: "#1b1f24" }}>
        {children}
      </body>
    </html>
  );
}
