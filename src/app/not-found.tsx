import Link from "next/link";

export default function NotFound() {
  return (
    <div className="text-center">
      <h1 className="mb-2 text-2xl font-bold">404 – Not found</h1>
      <Link href="/" className="text-blue-600 hover:underline">
        Back to home
      </Link>
    </div>
  );
}
