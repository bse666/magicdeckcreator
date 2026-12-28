import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import {
  type BuildResult,
  type CommanderTipsResult,
  type Tag,
  errorCode,
  sendJson,
} from '../api'
import { useCardImages } from '../cardImages'
import { EMPTY_SEARCH } from '../commanderSearch'
import CardName from '../components/CardName'
import CommanderPicker from '../components/CommanderPicker'
import CommanderTips from '../components/CommanderTips'
import DeckVariants from '../components/DeckVariants'
import { ColorSymbols, ManaCost } from '../components/ManaSymbols'
import TagHint from '../components/TagHint'
import TagInput from '../components/TagInput'
import { MAX_TAGS, sameTag, useTagLabel } from '../tags'
import { useMyCollections } from '../useMyCollections'

const FORMAT = 'commander'
const MAX_PICKED = 60

function CommanderDeck({
  name,
  collection,
  suggestUnowned,
}: {
  name: string
  collection: string | null
  suggestUnowned: boolean
}) {
  const { t } = useTranslation()
  const tagLabel = useTagLabel()
  const [info, setInfo] = useState<CommanderTipsResult | null>(null)
  // The player's choice of themes; null keeps the ones from the commander's text.
  const [chosen, setChosen] = useState<Tag[] | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [budget, setBudget] = useState('')
  const [building, setBuilding] = useState(false)
  const [build, setBuild] = useState<{ key: string; data: BuildResult | null; error?: string }>()
  const images = useCardImages([name, ...picked])
  const onResult = useCallback((result: CommanderTipsResult) => setInfo(result), [])

  const own = images.get(name)
  const label = own?.local_name ?? name
  const commander = info?.commanders[0]
  const derived = info?.tags ?? []
  const tags: Tag[] = (chosen ?? derived).map(({ kind, value }) => ({ kind, value }))
  const removed = derived.filter((tag) => !tags.some((other) => sameTag(tag, other)))
  const budgetEur = Number(budget) > 0 ? Number(budget) : null
  const key = JSON.stringify([tags, picked, collection, suggestUnowned, budgetEur])
  const shown = build?.key === key ? build : null

  async function buildDecks() {
    setBuilding(true)
    try {
      const data = await sendJson<BuildResult>('/api/builder/decks', 'POST', {
        format: FORMAT,
        commander: name,
        tags,
        include: picked,
        collection,
        suggest_unowned: Boolean(collection) && suggestUnowned,
        budget_eur: budgetEur,
      })
      setBuild({ key, data })
    } catch (error) {
      setBuild({ key, data: null, error: errorCode(error) })
    } finally {
      setBuilding(false)
    }
  }

  return (
    <>
      <div className="commander-chosen">
        {own?.normal && <img src={own.normal} alt={label} width={244} height={340} />}
        <div>
          <h3>
            {label} <ManaCost cost={commander?.mana_cost ?? null} />
          </h3>
          {commander && (
            <>
              <p className="hint">{commander.type_line}</p>
              <p>
                {t('commander.identity', {
                  colors:
                    commander.color_identity.map((c) => t(`themes.colorNames.${c}`)).join(', ') ||
                    t('commander.colorless'),
                })}{' '}
                <ColorSymbols colors={commander.color_identity} />
              </p>
            </>
          )}
        </div>
      </div>

      {info && (
        <section aria-labelledby="commander-themes-heading">
          <h3 id="commander-themes-heading">{t('commander.themes')}</h3>
          <p className="hint">{t('commander.themesHint')}</p>
          {tags.length === 0 && <p>{t('commander.noThemes')}</p>}
          <ul className="chips" aria-label={t('themes.selected')}>
            {tags.map((tag) => (
              <li key={`${tag.kind}:${tag.value}`}>
                <TagHint tag={tag} label={tagLabel(tag)}>
                  {tagLabel(tag)}
                </TagHint>
                <button
                  type="button"
                  aria-label={t('themes.remove', { tag: tagLabel(tag) })}
                  onClick={() => setChosen(tags.filter((other) => !sameTag(other, tag)))}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
          {removed.length > 0 && tags.length < MAX_TAGS && (
            <div className="related-tags">
              <p className="hint">{t('commander.suggestTheme')}</p>
              <ul className="chips">
                {removed.map((tag) => (
                  <li key={`${tag.kind}:${tag.value}`}>
                    <button
                      type="button"
                      aria-label={t('themes.hint.add', { tag: tagLabel(tag) })}
                      onClick={() => setChosen([...tags, { kind: tag.kind, value: tag.value }])}
                    >
                      + {tagLabel(tag)}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <TagInput
            tags={tags}
            onAdd={(tag) => setChosen([...tags, { kind: tag.kind, value: tag.value }])}
          />
        </section>
      )}

      <CommanderTips
        commanders={[name]}
        cards={picked.map((card) => ({ name: card, quantity: 1, board: 'main' }))}
        tags={chosen}
        collection={collection}
        suggestUnowned={suggestUnowned}
        onResult={onResult}
        onAdd={(card) =>
          setPicked((current) =>
            current.includes(card.name) || current.length >= MAX_PICKED
              ? current
              : [...current, card.name],
          )
        }
      />

      {picked.length > 0 && (
        <section className="commander-picked" aria-live="polite">
          <p>
            <strong>{t('commander.picked', { count: picked.length })}</strong>{' '}
            <span className="hint">{t('commander.pickedHint')}</span>
          </p>
          <ul className="chips">
            {picked.map((card) => (
              <li key={card}>
                <CardName name={card} images={images.get(card)} />
                <button
                  type="button"
                  aria-label={t('commander.unpick', {
                    card: images.get(card)?.local_name ?? card,
                  })}
                  onClick={() => setPicked(picked.filter((other) => other !== card))}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <label className="budget-choice">
        {t('budget.limit')}{' '}
        <input
          type="number"
          min={1}
          step={5}
          inputMode="decimal"
          value={budget}
          placeholder={t('budget.none')}
          onChange={(e) => setBudget(e.target.value)}
        />{' '}
        €<span className="hint"> {t('budget.hint')}</span>
      </label>
      <p>
        <button
          type="button"
          className="button commander-build"
          disabled={!info || building}
          onClick={() => void buildDecks()}
        >
          {building ? t('builder.building') : t('commander.build')}
        </button>
      </p>
      {shown?.error && (
        <p role="alert">
          {t(`builder.errors.${shown.error}`, { defaultValue: t('decks.errors.generic') })}
        </p>
      )}
      {shown?.data && (
        <DeckVariants
          result={shown.data}
          tagLabel={label}
          format={FORMAT}
          tags={shown.data.tags ?? tags}
          busy={building}
          collection={collection}
          suggestUnowned={Boolean(collection) && suggestUnowned}
          budget={budgetEur}
        />
      )}
    </>
  )
}

/** Build a Commander deck: choose the commander, look at tips for it, build around it. */
export default function CommanderPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(EMPTY_SEARCH)
  const name = params.get('name')
  const linked = params.get('collection')
  const collections = useMyCollections(linked)
  // Ignore a collection that no longer exists.
  const collection =
    linked && (collections === null || collections.some((c) => c.id === linked)) ? linked : null
  const suggestUnowned = params.get('unowned') === '1'

  function change(key: string, value: string | null, replace = true) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace })
  }

  return (
    <article className="commander-page">
      <h2>{t('commander.heading')}</h2>
      {collections && collections.length > 0 && (
        <label className="collection-choice">
          {t('collections.buildWith')}{' '}
          <select
            value={collection ?? ''}
            onChange={(e) => change('collection', e.target.value || null)}
          >
            <option value="">{t('collections.allCards')}</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      )}
      {collection && (
        <label className="unowned-choice">
          <input
            type="checkbox"
            checked={suggestUnowned}
            onChange={(e) => change('unowned', e.target.checked ? '1' : null)}
          />{' '}
          {t('collections.suggestUnowned')}
          <span className="hint"> {t('collections.suggestUnownedHint')}</span>
        </label>
      )}
      {name ? (
        <>
          <p>
            <button type="button" className="link-button" onClick={() => change('name', null, false)}>
              {t('commander.change')}
            </button>
          </p>
          <CommanderDeck
            key={name}
            name={name}
            collection={collection}
            suggestUnowned={suggestUnowned}
          />
        </>
      ) : (
        <>
          <p className="hint">{t('commander.teaser')}</p>
          <CommanderPicker
            collection={suggestUnowned ? null : collection}
            search={search}
            onSearch={setSearch}
            onPick={(picked) => change('name', picked, false)}
          />
        </>
      )}
    </article>
  )
}
