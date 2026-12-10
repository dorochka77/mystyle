import type { Metadata } from "next";
import { LegalPage, Req } from "@/features/legal/LegalPage";
import { OPERATOR } from "@/features/legal/legal";

export const metadata: Metadata = {
  alternates: { canonical: "/requisites" },
  title: "Реквизиты — MyFace Style",
};

const ROWS = [
  ["Исполнитель", `Индивидуальный предприниматель ${OPERATOR.name}`],
  ["ИНН", OPERATOR.inn],
  ["ОГРНИП", OPERATOR.ogrnip],
  ["Адрес для обращений", OPERATOR.address],
  ["Электронная почта", OPERATOR.email],
  ...(OPERATOR.phone ? [["Телефон", OPERATOR.phone] as const] : []),
];

export default function RequisitesPage() {
  return (
    <LegalPage title="Реквизиты">
      <dl className="divide-y divide-line border-y border-line">
        {ROWS.map(([k, v]) => (
          <div key={k} className="grid gap-1 py-3 md:grid-cols-3 md:gap-4">
            <dt className="text-sm text-muted">{k}</dt>
            <dd className="font-semibold break-words md:col-span-2">
              {k === "Исполнитель" ? (
                <>
                  Индивидуальный предприниматель <Req v={OPERATOR.name} />
                </>
              ) : (
                <Req v={v} />
              )}
            </dd>
          </div>
        ))}
      </dl>
    </LegalPage>
  );
}
