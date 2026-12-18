"use client";
import { useEffect, useState } from "react";

// Remembers the approver's name in this browser so they don't retype it each time.
export function useApprover() {
  const [name, setName] = useState("");
  useEffect(() => {
    try {
      setName(localStorage.getItem("approver") ?? "");
    } catch {}
  }, []);
  const save = (value: string) => {
    setName(value);
    try {
      localStorage.setItem("approver", value);
    } catch {}
  };
  return [name, save] as const;
}
