import ItemForm from "@/features/items/components/ItemForm";
import { createItemAction } from "@/features/items/actions";

export default function NewItemPage() {
  return (
    <>
      <h1 className="mb-6 text-2xl font-bold">New item</h1>
      <ItemForm action={createItemAction} />
    </>
  );
}
