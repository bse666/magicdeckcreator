import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import {
  type BuildResult,
  type BuiltCard,
  type DeckCreated,
  type Variant,
  sendJson,
} from "../api";
import { rememberDeck } from "../myDecks";

const GROUPS = ["creature", "spell", "other", "land"] as const;
type Group = (typeof GROUPS)[number];

function groupOf(card: BuiltCard): Group {
  const front = card.type_line.split(" // ")[0];
  if (front.includes("Land") && !front.includes("Creature")) return "land";
  if (front.includes("Creature")) return "creature";
  if (front.includes("Instant") || front.includes("Sorcery")) return "spell";
  return "other";
}

function Curve({ curve }: { curve: Record<string, number> }) {
  const { t } = useTranslation();
  const max = Math.max(1, ...Object.values(curve));
  return (
    <div className="curve" role="img" aria-label={t("builder.curveLabel")}>
      {Object.entries(curve).map(([mv, count]) => (
        <div key={mv} className="curve-bar">
          <span className="curve-count">{count}</span>
          <span
            className="curve-fill"
            style={{ height: `${(count / max) * 4}rem` }}
          />
          <span className="curve-mv">{mv === "6" ? "6+" : mv}</span>
        </div>
      ))}
    </div>
  );
}

function VariantView({
  variant,
  tagLabel,
  format,
}: Props & { variant: Variant }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const stats = variant.stats;

  async function save() {
    setSaving(true);
    setFailed(false);
    try {
      const created = await sendJson<DeckCreated>("/api/decks", "POST", {
        name: t("builder.deckName", {
          tags: tagLabel,
          archetype: t(`builder.archetypes.${variant.archetype}`),
        }),
        format,
        notes: "",
        cards: variant.cards.map(({ name, quantity, board }) => ({
          name,
          quantity,
          board,
        })),
      });
      rememberDeck(created.id, created.edit_token);
      void navigate(`/decks/${created.id}`);
    } catch {
      setFailed(true);
      setSaving(false);
    }
  }

  return (
    <div className="variant">
      <p>{t(`builder.descriptions.${variant.archetype}`)}</p>
      <ul className="stats">
        <li>
          {t("builder.colors", {
            colors: variant.colors
              .map((c) => t(`themes.colorNames.${c}`))
              .join(", "),
          })}
        </li>
        <li>
          {t("builder.counts", {
            spells: stats.spells,
            lands: stats.lands,
            creatures: stats.creatures,
          })}
        </li>
        <li>
          {t("builder.averageMv", {
            value: stats.average_mana_value.toFixed(2),
          })}
        </li>
        <li>{t("builder.themeCards", { count: stats.theme_cards })}</li>
        <li>
          {Object.entries(stats.functions)
            .filter(([role]) => role !== "creature")
            .map(([role, count]) => t(`builder.functions.${role}`, { count }))
            .join(" · ")}
        </li>
      </ul>
      <Curve curve={stats.curve} />
      {variant.validation && !variant.validation.legal && (
        <p className="not-legal">{t("builder.notLegal")}</p>
      )}
      <div className="variant-groups">
        {GROUPS.map((group) => {
          const cards = variant.cards.filter((c) => groupOf(c) === group);
          if (cards.length === 0) return null;
          const total = cards.reduce((sum, c) => sum + c.quantity, 0);
          return (
            <section key={group}>
              <h4>{t(`builder.groups.${group}`, { count: total })}</h4>
              <table className="cards">
                <tbody>
                  {cards.map((card) => (
                    <tr
                      key={card.name}
                      className={
                        card.theme.length > 0 ? "theme-card" : undefined
                      }
                    >
                      <td>{card.quantity}</td>
                      <td>{card.name}</td>
                      <td>{card.mana_cost}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          );
        })}
      </div>
      <p className="hint">{t("builder.themeHint")}</p>
      <button
        type="button"
        className="button"
        disabled={saving}
        onClick={() => void save()}
      >
        {t("builder.save")}
      </button>
      {failed && <p role="alert">{t("decks.errors.generic")}</p>}
    </div>
  );
}

interface Props {
  tagLabel: string;
  format: string;
}

export default function DeckVariants({
  result,
  ...props
}: Props & { result: BuildResult }) {
  const { t } = useTranslation();
  const [active, setActive] = useState(0);
  const variant = result.variants[Math.min(active, result.variants.length - 1)];
  return (
    <section className="variants" aria-labelledby="variants-heading">
      <h3 id="variants-heading">{t("builder.variantsHeading")}</h3>
      <div role="tablist" className="tabs">
        {result.variants.map((v, i) => (
          <button
            key={v.archetype}
            type="button"
            role="tab"
            aria-selected={i === active}
            onClick={() => setActive(i)}
          >
            {t(`builder.archetypes.${v.archetype}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        <VariantView key={variant.archetype} variant={variant} {...props} />
      </div>
    </section>
  );
}
