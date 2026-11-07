import Link from "next/link";
import DeleteButton from "@/features/items/components/DeleteButton";
import { listItems } from "@/lib/db";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const items = await listItems();

  return (
    <>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">Items</h1>
        <Link
          href="/items/new"
          className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          New item
        </Link>
      </div>

      {items.length === 0 ? (
        <p className="text-gray-500">No items yet.</p>
      ) : (
        <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {items.map((item) => (
            <li key={item.id} className="flex items-center justify-between p-4">
              <div>
                <p className="font-medium">
                  {item.name}
                  <span
                    className={`ml-2 rounded-full px-2 py-0.5 text-xs ${
                      item.status === "active"
                        ? "bg-green-100 text-green-700"
                        : "bg-gray-100 text-gray-600"
                    }`}
                  >
                    {item.status}
                  </span>
                </p>
                {item.description && (
                  <p className="text-sm text-gray-500">{item.description}</p>
                )}
              </div>
              <div className="flex items-center gap-4">
                <Link
                  href={`/items/${item.id}/edit`}
                  className="text-sm text-blue-600 hover:underline"
                >
                  Edit
                </Link>
                <DeleteButton id={item.id} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
