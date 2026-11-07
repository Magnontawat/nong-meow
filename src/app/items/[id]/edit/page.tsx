import { notFound } from "next/navigation";
import ItemForm from "@/features/items/components/ItemForm";
import { updateItemAction } from "@/features/items/actions";
import { getItem } from "@/lib/db";

export default async function EditItemPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const item = await getItem(id);
  if (!item) notFound();

  return (
    <>
      <h1 className="mb-6 text-2xl font-bold">Edit item</h1>
      <ItemForm action={updateItemAction.bind(null, id)} item={item} />
    </>
  );
}
