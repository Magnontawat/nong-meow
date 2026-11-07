"use client";

import { deleteItemAction } from "@/features/items/actions";

export default function DeleteButton({ id }: { id: string }) {
  return (
    <form
      action={deleteItemAction.bind(null, id)}
      onSubmit={(e) => {
        if (!confirm("Delete this item?")) e.preventDefault();
      }}
    >
      <button type="submit" className="text-sm text-red-600 hover:underline">
        Delete
      </button>
    </form>
  );
}
