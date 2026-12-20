"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { FieldLabel, Select } from "@/components/ui";
import { apiFetch } from "@/lib/api";

/** The bus company to sign in to. Not shown while there is only one. */
export function OperatorSelect({ value, onChange }: { value: string; onChange: (code: string) => void }) {
  const { locale } = useAuth();
  const [operators, setOperators] = useState<any[]>([]);

  useEffect(() => {
    apiFetch("/public/operators", { skipAuth: true })
      .then((res) => {
        const items: any[] = res.items || [];
        setOperators(items);
        if (items.length && !items.some((o) => o.operator_code === value)) onChange(items[0].operator_code);
      })
      .catch(() => setOperators([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (operators.length < 2) return null;
  return (
    <div>
      <FieldLabel required>Bus Operator</FieldLabel>
      <Select
        value={value}
        onChange={onChange}
        options={operators.map((o) => ({
          value: o.operator_code,
          label: `${o.operator_code} — ${(locale === "km" && o.display_name_km) || o.display_name}`,
        }))}
      />
    </div>
  );
}
