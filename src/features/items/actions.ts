"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import * as db from "@/lib/db";
import type { ItemInput, ItemStatus } from "@/features/items/types";

export interface FormState {
  error?: string;
}

function parseForm(formData: FormData): ItemInput | { error: string } {
  const name = String(formData.get("name") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const status: ItemStatus =
    formData.get("status") === "inactive" ? "inactive" : "active";

  if (!name) return { error: "Name is required." };
  return { name, description, status };
}

export async function createItemAction(
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  const parsed = parseForm(formData);
  if ("error" in parsed) return parsed;

  await db.createItem(parsed);
  revalidatePath("/");
  redirect("/");
}

export async function updateItemAction(
  id: string,
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  const parsed = parseForm(formData);
  if ("error" in parsed) return parsed;

  const updated = await db.updateItem(id, parsed);
  if (!updated) return { error: "Item not found." };
  revalidatePath("/");
  redirect("/");
}

export async function deleteItemAction(id: string): Promise<void> {
  await db.deleteItem(id);
  revalidatePath("/");
}
