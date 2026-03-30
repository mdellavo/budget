export default function HelpPage() {
  return (
    <div className="p-4 md:p-8 max-w-3xl">
      <h1 className="text-2xl font-bold text-gray-900 mb-2">Help &amp; Documentation</h1>
      <p className="text-gray-500 mb-8">Reference guide for all features in Budget.</p>

      {/* Table of contents */}
      <nav className="mb-10 bg-gray-50 border border-gray-200 rounded-lg p-5">
        <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3">
          Contents
        </h2>
        <ol className="space-y-1 text-sm text-indigo-600 list-decimal list-inside">
          <li>
            <a href="#overview" className="hover:underline">
              Overview
            </a>
          </li>
          <li>
            <a href="#budgets" className="hover:underline">
              Budgets
            </a>
          </li>
          <li>
            <a href="#transactions" className="hover:underline">
              Transactions
            </a>
          </li>
          <li>
            <a href="#categories" className="hover:underline">
              Categories &amp; Classification
            </a>
          </li>
          <li>
            <a href="#monthly" className="hover:underline">
              Monthly Reports
            </a>
          </li>
          <li>
            <a href="#yearly" className="hover:underline">
              Yearly Reports
            </a>
          </li>
          <li>
            <a href="#recurring" className="hover:underline">
              Recurring Charges
            </a>
          </li>
          <li>
            <a href="#trends" className="hover:underline">
              Category Trends
            </a>
          </li>
          <li>
            <a href="#accounts" className="hover:underline">
              Accounts
            </a>
          </li>
          <li>
            <a href="#merchants" className="hover:underline">
              Merchants &amp; Deduplication
            </a>
          </li>
          <li>
            <a href="#card-holders" className="hover:underline">
              Card Holders
            </a>
          </li>
          <li>
            <a href="#imports" className="hover:underline">
              Importing Transactions
            </a>
          </li>
          <li>
            <a href="#duplicates" className="hover:underline">
              Duplicate Transactions
            </a>
          </li>
          <li>
            <a href="#mixed-categories" className="hover:underline">
              Mixed Categories
            </a>
          </li>
          <li>
            <a href="#transfers" className="hover:underline">
              Transfers &amp; Double Counting
            </a>
          </li>
          <li>
            <a href="#low-confidence" className="hover:underline">
              Low Confidence Review
            </a>
          </li>
          <li>
            <a href="#atm-report" className="hover:underline">
              ATM Fee Report
            </a>
          </li>
          <li>
            <a href="#alerts" className="hover:underline">
              Alerts
            </a>
          </li>
          <li>
            <a href="#forecast" className="hover:underline">
              Forecast
            </a>
          </li>
          <li>
            <a href="#tags" className="hover:underline">
              Tags
            </a>
          </li>
          <li>
            <a href="#simplefin" className="hover:underline">
              SimpleFIN
            </a>
          </li>
          <li>
            <a href="#debug" className="hover:underline">
              Debug / API Usage
            </a>
          </li>
        </ol>
      </nav>

      <div className="space-y-12">
        {/* Overview */}
        <section id="overview">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Overview</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              A high-level snapshot of your income, expenses, and savings. Every number, chart, and
              table on this page reflects the selected date window.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Date filter</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>All time / Month to date / Year to date</strong> — one-click presets that
                instantly scope all stats, charts, and tables to the chosen window. Month to date is
                selected by default on first visit.
              </li>
              <li>
                <strong>From / To dropdowns</strong> — pick any start and end month for a custom
                range. Selecting a custom range deselects the active preset.
              </li>
              <li>
                The selected filter is stored in the URL, so the browser back button restores it
                after navigating away. Clearing the URL params resets to Month to date.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Stat cards</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Total Transactions</strong>, <strong>Income</strong>,{" "}
                <strong>Expenses</strong>, <strong>Net Change</strong>, and{" "}
                <strong>Savings Rate</strong> — all scoped to the selected date window.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Budget alerts</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Shown only when the <em>Month to date</em> preset is active. Lists any budgets that
                are approaching or over their monthly limit, with a direct link to the relevant
                transactions.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Money Flow (Sankey)</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Flows from income sources on the left, through the total income pool in the middle,
                to expense categories and savings on the right. Band width is proportional to dollar
                amount.
              </li>
              <li>
                <strong>Click any node</strong> to jump to Transactions filtered to that income
                source or expense category.
              </li>
              <li>Hover over any band or node to see exact amounts and percentages.</li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">
              Spending by Category (donut)
            </h3>
            <ul className="list-disc list-inside space-y-1">
              <li>Proportional breakdown of all expense categories for the selected period.</li>
              <li>
                <strong>Click any slice</strong> to jump to Transactions filtered to that category.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Breakdown tables</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Income by Category</strong> and <strong>Expenses by Category</strong> tables
                list each category with its total for the selected period.
              </li>
              <li>Click any category name to jump to its transactions.</li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations for the selected
                time window. The result is cached; click <strong>Regenerate</strong> to get a fresh
                analysis. The summary may include <strong>clickable links</strong> to filtered
                transaction views for referenced categories, merchants, or uncategorized
                transactions.
              </li>
            </ul>
          </div>
        </section>

        {/* Budgets */}
        <section id="budgets">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Budgets</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Set monthly spending limits and track your progress against them.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Budget cards</strong> — each card shows the category or subcategory, the
                monthly limit, amount spent so far, a progress bar, the percentage used, and a
                severity badge (on track / approaching / over budget).
              </li>
              <li>
                <strong>Forecast</strong> — projects end-of-month spend at the current daily rate,
                shown as a secondary percentage on each card.
              </li>
              <li>
                <strong>Need/Want badge</strong> — each card shows whether the category is
                classified as a Need or a Want (set on the Categories page).
              </li>
              <li>
                <strong>Historical chart</strong> — shows spending for that category over the past 6
                months alongside the budget limit, so you can see whether this month is typical.
              </li>
              <li>
                <strong>Add budget</strong> — create a budget scoped to a full category or a
                specific subcategory, and set the monthly limit.
              </li>
              <li>
                <strong>Edit / Delete</strong> — update the limit or remove a budget at any time.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Budget Wizard</h3>
            <p>Automatically generates budget suggestions based on your spending history.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Custom mode</strong> — suggests limits based on your own average monthly
                spending over a configurable look-back period (e.g. last 3 or 6 months).
              </li>
              <li>
                <strong>50/30/20 mode</strong> — allocates income across Needs (50%), Wants (30%),
                and Savings (20%) using the Need/Want classification on each category. Requires
                categories to be classified first.
              </li>
              <li>
                Review and adjust every suggestion before creating them. Already-budgeted categories
                are skipped automatically.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations based on the current
                month's budget performance. The result is cached; click <strong>Regenerate</strong>{" "}
                to get a fresh analysis. The summary may include <strong>clickable links</strong> to
                filtered transaction views for referenced categories, merchants, or uncategorized
                transactions.
              </li>
            </ul>
          </div>
        </section>

        {/* Transactions */}
        <section id="transactions">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Transactions</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Browse, filter, edit, and re-enrich every transaction in the database.</p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Filtering</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Filter bar</strong> — the primary row shows date range, merchant,
                description, category, subcategory, and account. Click <strong>More filters</strong>{" "}
                to reveal advanced filters: amount min/max, cardholder, tag, recurring, refund,
                international, payment channel, and uncategorized. A badge shows how many advanced
                filters are active when the panel is collapsed. The account filter is a multiselect
                dropdown — choose one or more exact account names to filter by (OR logic).
                Autocomplete is available for merchant, category, subcategory, cardholder, and tag
                fields.
              </li>
              <li>
                <strong>Natural-language search</strong> — type a plain-English query (e.g. "coffee
                shops last month" or "subscriptions over $10") and Claude translates it into filter
                parameters automatically.
              </li>
              <li>All active filters are stored in the URL for easy sharing and bookmarking.</li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Sorting</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Click any column header (Date, Description, Merchant, Category, Amount, Account) to
                sort ascending or descending.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Editing</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Inline edit</strong> — click any transaction row to edit it directly:
                merchant (with live autocomplete), category, subcategory, description, notes, and
                cardholder. Clearing a field removes the association.
              </li>
              <li>
                New merchant and category names are created automatically on save (find-or-create).
              </li>
              <li>
                <strong>Exclude / Include</strong> — the edit modal has an <em>Exclude</em> button
                that removes the transaction from all income and expense calculations (monthly,
                yearly, overview). Excluded rows are still visible in the list with an
                &ldquo;excluded&rdquo; badge. Click <em>Include</em> in the modal to reverse it.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Confidence indicator</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                A small amber <strong>?</strong> badge appears next to the description when
                Claude&rsquo;s confidence in the enrichment is below 60 out of 100. This typically
                means the transaction description was ambiguous or the merchant was hard to
                identify. Use the edit modal to correct the enrichment.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">
              Transaction alert indicators
            </h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                A small red <strong>⚠</strong> badge appears when Claude rates a transaction&rsquo;s
                suspicion score at 50 or above. Hover over the badge to see the reason.
              </li>
              <li>
                A small amber <strong>!</strong> badge appears when a transaction has one or more
                active pattern-based alerts (unusual amount, new merchant, bill increase, or
                possible duplicate).
              </li>
              <li>
                The transaction detail modal shows the score and a one-sentence reason under
                &ldquo;Suspicious&rdquo;, and lists any active alerts with dismiss buttons.
              </li>
              <li>
                Use the <em>Suspicious only</em> filter in the Advanced panel to list all suspicious
                transactions. See the{" "}
                <a href="#alerts" className="underline">
                  Alerts
                </a>{" "}
                section for the full unified alerts feed.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Bulk actions</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Re-enrich</strong> — select one or more rows and send them back to Claude
                for fresh merchant and category detection.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Other</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Merchant logos are shown next to merchant names in the table (requires a logo.dev
                token in your environment).
              </li>
              <li>Transactions are paginated; click "Load more" to fetch the next page.</li>
              <li>
                <strong>Empty state</strong> — when no data has been imported yet, all pages show a{" "}
                <em>No transactions yet. Import a CSV to get started.</em> prompt with a link to the
                Imports page. When there is data but no results match the current filters, the
                message changes to <em>No transactions match your filters.</em>
              </li>
            </ul>
          </div>
        </section>

        {/* Categories */}
        <section id="categories">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">
            Categories &amp; Classification
          </h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Browse spending by category and subcategory, and set Need/Want classifications.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Date filter</strong> — narrow the breakdown to a custom date range.
              </li>
              <li>
                <strong>Category cards</strong> — each card shows the category name, total spending,
                a donut chart of subcategory proportions, and a sortable subcategory table (sort by
                total, transaction count, or name).
              </li>
              <li>
                <strong>Need/Want toggle</strong> — classify each category and subcategory as a{" "}
                <em>Need</em> (essential spending) or a <em>Want</em> (discretionary). This
                classification drives the Budget Wizard's 50/30/20 mode.
              </li>
              <li>
                <strong>Drill down</strong> — click a category or subcategory name to view its
                transactions.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations for the selected
                date range. The result is cached; click <strong>Regenerate</strong> to get a fresh
                analysis. The summary may include <strong>clickable links</strong> to filtered
                transaction views for referenced categories, merchants, or uncategorized
                transactions.
              </li>
            </ul>
          </div>
        </section>

        {/* Monthly */}
        <section id="monthly">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Monthly Reports</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Detailed breakdown of income and spending for a single calendar month.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Month selector</strong> — pick any month from the sidebar (grouped by year);
                the report updates instantly. Loads the most recent month on first visit.
              </li>
              <li>
                <strong>Stat cards</strong> — income, expenses, net, and savings rate for the
                selected month, plus a link to all transactions in that month.
              </li>
              <li>
                <strong>Sunburst chart</strong> — hierarchical spending visualization with
                categories on the inner ring and subcategories on the outer ring. Click a segment to
                zoom in; click the centre to zoom back out.
              </li>
              <li>
                <strong>Category table</strong> — nested category and subcategory rows with totals
                and month-over-month percentage changes. Click any name to open Transactions
                filtered to that category and month.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations for the selected
                month. The result is cached per month; click <strong>Regenerate</strong> to get a
                fresh analysis. The summary may include <strong>clickable links</strong> to filtered
                transaction views for referenced categories, merchants, or uncategorized
                transactions.
              </li>
            </ul>
          </div>
        </section>

        {/* Yearly */}
        <section id="yearly">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Yearly Reports</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Detailed breakdown of income and spending for a full calendar year.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Year selector</strong> — pick any year from the sidebar; the report updates
                instantly.
              </li>
              <li>
                <strong>Stat cards</strong> — income, expenses, net, and savings rate for the
                selected year, with year-over-year percentage changes.
              </li>
              <li>
                <strong>Sunburst chart</strong> — same hierarchical visualization as Monthly, scoped
                to the full year. Click a segment to zoom in; click the centre to zoom back out.
              </li>
              <li>
                <strong>Category table</strong> — nested category and subcategory rows with totals
                and year-over-year percentage changes. Click any name to open Transactions filtered
                to that category and year.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations for the selected
                year. The result is cached per year; click <strong>Regenerate</strong> to get a
                fresh analysis. The summary may include <strong>clickable links</strong> to filtered
                transaction views for referenced categories, merchants, or uncategorized
                transactions.
              </li>
            </ul>
          </div>
        </section>

        {/* Recurring */}
        <section id="recurring">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Recurring Charges</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              Claude automatically detects recurring charges (subscriptions, bills, etc.) during
              enrichment based on transaction history.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Date filter</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Use the <strong>From / To</strong> date pickers to narrow the list to a specific
                window (defaults to the last 6 months). Click <strong>Apply</strong> to update the
                view. The selected range is stored in the URL.
              </li>
            </ul>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Summary cards</strong> — total monthly cost, quarterly cost, annual cost,
                and subscription count across all detected recurring items.
              </li>
              <li>
                <strong>Category breakdown</strong> — aggregated recurring spend grouped by category
                and subcategory.
              </li>
              <li>
                <strong>Detail table</strong> — merchant (with logo), category, typical amount,
                frequency (weekly / biweekly / monthly / quarterly / annual), monthly equivalent
                cost, occurrence count, last charge date, and estimated next charge date.
              </li>
              <li>
                <strong>Overdue detection</strong> — if the estimated next charge date has passed,
                it is shown in bold red so you can check whether the charge appeared.
              </li>
              <li>
                <strong>Sort</strong> — sort by merchant, category, amount, frequency, monthly cost,
                occurrences, last charge, or next charge.
              </li>
              <li>Click a merchant name to view all of its transactions.</li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations for the selected
                date range. The result is cached; click <strong>Regenerate</strong> to get a fresh
                analysis. The summary may include <strong>clickable links</strong> to filtered
                transaction views for referenced categories or merchants.
              </li>
            </ul>
          </div>
        </section>

        {/* Trends */}
        <section id="trends">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Category Trends</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Visualize how spending in each category changes month over month.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Date range</strong> — choose a start and end month with the From/To pickers,
                then click Apply. The selected range is saved in the URL.
              </li>
              <li>
                <strong>Multi-line chart</strong> — one line per expense category, showing monthly
                totals over the selected range. Hover over any point to see the exact amount.
              </li>
              <li>
                Useful for spotting categories where spending is growing or shrinking over time.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summary</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Claude generates a narrative, key insights, and recommendations for the selected
                date range. The result is cached; click <strong>Regenerate</strong> to get a fresh
                analysis. The summary may include <strong>clickable links</strong> to filtered
                transaction views for referenced categories or merchants.
              </li>
            </ul>
          </div>
        </section>

        {/* Accounts */}
        <section id="accounts">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Accounts</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>View all bank and credit card accounts that have been imported.</p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Account list</strong> — shows account name, institution, type (checking,
                savings, credit card, etc.), date created, transaction count, and total amount.
              </li>
              <li>
                <strong>Filter &amp; sort</strong> — filter by name, institution, or type; sort by
                any column.
              </li>
              <li>
                <strong>Drill down</strong> — click an account name to open Transactions filtered to
                that account.
              </li>
              <li>
                <strong>View details</strong> — click the ⓘ icon on any row to open a read-only
                summary of all account fields. If the account was imported via SimpleFIN, the raw
                JSON data from the bank is shown here too.
              </li>
              <li>
                <strong>Edit</strong> — click the pencil icon on any row to edit the account name,
                institution, or type. Transaction count and total are shown for reference and cannot
                be edited.
              </li>
              <li>
                <strong>Delete</strong> — inside the edit modal, click{" "}
                <em>Delete account and all transactions…</em> and confirm to permanently remove the
                account and every transaction associated with it.
              </li>
              <li>If no accounts exist yet, a link to the Imports page is shown.</li>
            </ul>
          </div>
        </section>

        {/* Merchants */}
        <section id="merchants">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">
            Merchants &amp; Deduplication
          </h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              Merchants are detected and normalized by Claude during import. This page lets you
              view, edit, and merge them.
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Merchant list</strong> — logo, name, location, transaction count, and total
                spend. Filter by name or location; sort by any column.
              </li>
              <li>
                <strong>Edit</strong> — click a merchant row to open the detail modal; edit the
                name, location, and website URL.
              </li>
              <li>
                <strong>View transactions</strong> — each detail modal links to Transactions
                filtered to that merchant.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Merge Duplicates</h3>
            <p>
              Claude scans all merchant names and returns groups of likely duplicates (e.g.
              "Starbucks" and "STARBUCKS #0423").
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>For each group, set a canonical name and click Merge, or skip the group.</li>
              <li>
                All transactions from the merged merchants are reassigned to the canonical merchant.
              </li>
              <li>Merchants with the same name but different locations are kept separate.</li>
            </ul>
          </div>
        </section>

        {/* Card Holders */}
        <section id="card-holders">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Card Holders</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              Track spending by individual cardholder on shared accounts. Card holder data is
              detected from your CSV if the bank includes it.
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Cardholder list</strong> — shows last 4 digits of the card number, the
                assigned name (if any), transaction count, and total spend.
              </li>
              <li>
                <strong>Assign a name</strong> — click the edit icon to assign a friendly name to a
                card number (e.g. "Alice" for card ending in 1234).
              </li>
              <li>
                <strong>Filter</strong> — filter by last 4 digits or cardholder name.
              </li>
              <li>
                <strong>Drill down</strong> — click a cardholder row to view their transactions in
                the Transactions page.
              </li>
            </ul>
          </div>
        </section>

        {/* Imports */}
        <section id="imports">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Importing Transactions</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>Import transactions from a CSV file exported from your bank or credit card.</p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Uploading a file</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Enter an account name (required), optionally select the account type (checking,
                savings, credit card, investment, cash), and choose your CSV file.
              </li>
              <li>
                Claude automatically detects which columns map to date, description, and amount — no
                manual column mapping needed.
              </li>
              <li>
                Each transaction is fingerprinted by its account, date, amount, and description.
                Re-importing an overlapping CSV skips already-present rows and preserves their
                enrichment data. Two genuine identical purchases on the same day are kept
                separately.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Background enrichment</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                After upload, Claude processes transactions in batches to assign merchants,
                categories, subcategories, and recurring flags.
              </li>
              <li>
                A progress bar shows how many rows have been processed out of the total. Skipped
                duplicate rows count toward progress and are reported separately once the import
                completes.
              </li>
              <li>
                <strong>Abort</strong> — cancel an in-progress enrichment job; already-enriched rows
                are kept.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Import history</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                All imports are listed with filename, account, date, row count, transaction count,
                <strong>Dupes</strong> (rows already in the database when the file was imported),
                and status (complete / in-progress / aborted).
              </li>
              <li>
                <strong>Re-enrich</strong> — run enrichment again on a completed import to
                re-classify its transactions (e.g. after updating category or merchant data).
              </li>
              <li>
                <strong>Delete</strong> — permanently removes the import record and all its
                transactions. An inline confirmation (&ldquo;Delete all transactions? Yes /
                Cancel&rdquo;) prevents accidental deletion. Transfer links from other imports that
                pointed at deleted transactions are automatically cleared.
              </li>
              <li>Click the transaction count to view that import's transactions.</li>
              <li>
                <strong>Import detail view</strong> — click an import filename to open a detail page
                showing transaction count, total amount, date range, skipped duplicates, and a
                monthly histogram of transaction volume. A <em>View transactions</em> button links
                directly to the filtered Transactions page.
              </li>
            </ul>
          </div>
        </section>

        {/* Tags */}
        <section id="tags">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Tags</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              Tags are labels attached to individual transactions. They provide a flexible way to
              group and find transactions that don&apos;t fit neatly into a single category — for
              example, tagging expenses that belong to a specific trip, project, or event.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">How tags are assigned</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>AI enrichment</strong> — Claude suggests tags automatically when
                transactions are imported, based on the merchant and description.
              </li>
              <li>
                <strong>Manual tagging</strong> — open any transaction&apos;s edit modal from the
                Transactions page and add or remove tags in the Tags field. Multiple tags can be
                applied to a single transaction.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Tags page</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Lists every tag with its transaction count and total amount across all tagged
                transactions.
              </li>
              <li>
                Use the <strong>Name</strong> filter to search for a specific tag by name.
              </li>
              <li>
                Click any column header to sort by that column. Clicking the same header again
                toggles between ascending and descending order.
              </li>
              <li>
                Click a tag name to navigate to the Transactions page pre-filtered to show only
                transactions with that tag.
              </li>
            </ul>
          </div>
        </section>

        {/* Duplicates */}
        <section id="duplicates">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Duplicate Transactions</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              The Duplicates page surfaces transaction groups that share the same account, date, and
              amount. This can happen when the same transaction appears in two overlapping CSV
              exports, or when a bank records a single charge twice.
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Each duplicate group is shown as a card with the shared date, amount, and account in
                the header, and each matching transaction as a row below.
              </li>
              <li>
                Click <strong>Exclude</strong> on any row to remove it from analytics. The row
                disappears from the Duplicates page; if only one transaction remains in the group,
                the card collapses automatically.
              </li>
              <li>
                Excluded transactions are still visible in the Transactions list with an
                &ldquo;excluded&rdquo; badge and can be re-included from the edit modal at any time.
              </li>
              <li>
                Note: transactions are deduplicated by fingerprint when imported, so truly identical
                rows (same account, date, amount, and description) in the same CSV are only imported
                once. The Duplicates page catches cases where the description differs slightly or
                where the same transaction appears in two different CSV files.
              </li>
            </ul>
          </div>
        </section>

        {/* Mixed Categories */}
        <section id="mixed-categories">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Mixed Categories</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              The Mixed Categories page finds merchants whose transactions are spread across more
              than one category — for example, &ldquo;Amazon&rdquo; appearing under both
              &ldquo;Shopping&rdquo; and &ldquo;Groceries&rdquo;. Resolving these inconsistencies
              makes category totals and reports more accurate.
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Each card shows the merchant name, the categories involved (as colour-coded badges),
                and a table of every transaction for that merchant.
              </li>
              <li>
                Use the row checkboxes or the header checkbox to select transactions. The header
                checkbox supports an indeterminate state when only some rows are selected.
              </li>
              <li>
                A sticky bar appears at the bottom when one or more transactions are selected. Enter
                a new <strong>Category</strong> and/or <strong>Subcategory</strong> and click{" "}
                <strong>Apply</strong> to bulk-reassign them.
              </li>
              <li>
                After applying, the page reloads — merchants whose transactions now all share the
                same category disappear from the list automatically.
              </li>
              <li>Excluded transactions are not counted when detecting mixed categories.</li>
            </ul>
          </div>
        </section>

        {/* Transfers */}
        <section id="transfers">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">
            Transfers &amp; Double Counting
          </h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              When you transfer money between accounts (e.g. from checking to savings), both legs of
              the transfer appear as separate transactions in your imports: a debit on the source
              account and a credit on the destination account. The app automatically assigns these
              the <strong>Transfer</strong> category, which is excluded from all income and expense
              totals — so neither leg inflates your spending or income figures.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Auto-matching</h3>
            <p>
              After each import, the app attempts to link the two legs of every transfer pair. Two
              transactions are considered a pair when they:
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Both have the <em>transfer</em> payment channel
              </li>
              <li>Have opposite signs and the same absolute amount</li>
              <li>Occur within 5 calendar days of each other (to allow for settlement delays)</li>
              <li>Belong to different accounts</li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Transfers page</h3>
            <p>
              The Transfers page shows all transfer-channel transactions split into two sections:
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Matched Pairs</strong> — both legs were found and linked. Each pair shows
                the debit and credit side. Click <strong>Unlink</strong> to break the association.
              </li>
              <li>
                <strong>Unmatched Transfers</strong> — one leg is present but its counterpart is
                missing or was categorised differently. A yellow warning icon flags these rows.
                Common causes: only one account was imported, the other leg was categorised under a
                different category, or the dates are more than 5 days apart.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Re-match</h3>
            <p>
              If you fix a miscategorised transfer (e.g. re-categorise it to <em>Transfer</em> in
              the edit modal), click <strong>Re-match</strong> on the Transfers page to re-run the
              matching algorithm for your account. Already-linked pairs are not affected.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Edit modal</h3>
            <p>
              When editing a transaction that has a linked counterpart, a blue info card shows the
              link. Click <strong>Unlink</strong> inside the modal to clear both sides of the
              association.
            </p>
          </div>
        </section>

        <section id="low-confidence">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Low Confidence Review</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              The <strong>Low Confidence</strong> page (Reports → Low Confidence) lists all
              transactions where Claude scored its own enrichment below 60 out of 100. These are
              transactions where the merchant or category assignment was uncertain — common causes
              include ambiguous descriptions, new merchants, or unusual transaction formats.
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                The table shows score, date, account, description, amount, raw description, and
                category. Results are sorted by date descending and loaded 50 at a time — click{" "}
                <strong>Load more</strong> at the bottom to fetch additional pages.
              </li>
              <li>
                Use the filter bar above the table to narrow results by date range, description
                keyword, account, amount range (min/max), or category. Click <strong>Apply</strong>{" "}
                to search and <strong>Clear</strong> to reset. The count line shows
                &ldquo;(filtered)&rdquo; when filters are active.
              </li>
              <li>
                Select one or more rows using the checkboxes and click{" "}
                <strong>Re-enrich selected</strong> to send them back to Claude for fresh merchant
                and category detection.
              </li>
              <li>
                After re-enrichment, rows whose score improved to 60 or above are automatically
                removed from the list.
              </li>
              <li>
                On the Import Detail page, the <strong>Low confidence</strong> stat card is a
                clickable link when its count is non-zero. Clicking it opens this page pre-filtered
                to only show low-confidence transactions from that import. A notice bar at the top
                confirms the filter and provides a <em>View all</em> link to return to the global
                view.
              </li>
            </ul>
          </div>
        </section>

        <section id="atm-report">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">ATM Fee Report</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              The <strong>ATM Fee Report</strong> page (Reports → ATM Fees) identifies ATM
              transactions that include a surcharge and totals the fee amounts across different time
              periods.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">How fees are detected</h3>
            <p>
              An ATM transaction is considered to include a fee when its amount is <em>not</em> a
              round multiple of $5 (e.g. $20.00, $25.00, or $40.00). A transaction of $23.50 is
              treated as a $20 withdrawal plus a $3.50 surcharge. The fee is calculated as{" "}
              <code>abs(amount) mod $5</code>.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Period filters</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Month to date</strong> — transactions from the first day of the current
                month to today.
              </li>
              <li>
                <strong>Year to date</strong> — transactions from January 1st of the current year to
                today.
              </li>
              <li>
                <strong>All time</strong> — all ATM fee transactions in your history.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Summary cards</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Fee transactions</strong> — count of ATM transactions with a non-round
                amount.
              </li>
              <li>
                <strong>Total ATM charges</strong> — sum of the full transaction amounts (withdrawal
                + fee).
              </li>
              <li>
                <strong>Total fees</strong> — sum of the surcharge portions only (highlighted in
                red).
              </li>
            </ul>
          </div>
        </section>

        <section id="alerts">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Alerts</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              The <strong>Alerts</strong> page (Reports → Alerts) is a unified feed of transactions
              that need your attention. It combines two sources:
            </p>
            <ul className="list-disc list-inside space-y-1">
              <li>
                <strong>Suspicious</strong> — transactions with a Claude-assigned suspicion score of
                50 or higher. Each row shows the score and a one-sentence reason for the flag.
                Common triggers: large ATM withdrawals, international charges, P2P transfers to
                unknown recipients, or unrecognized merchants.
              </li>
              <li>
                <strong>Unusual Amount</strong> — a charge at a known merchant (5+ prior
                transactions) that is more than 2× the median of previous charges there.
              </li>
              <li>
                <strong>New Merchant</strong> — the first-ever transaction at a merchant you have
                not seen before.
              </li>
              <li>
                <strong>Bill Increase</strong> — a recurring merchant charged at least 10% more than
                the immediately preceding charge (e.g. a subscription price increase).
              </li>
              <li>
                <strong>Possible Duplicate</strong> — same account, same merchant, same amount, and
                within 3 days of another transaction.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Filtering</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Use the type chips at the top (All · Suspicious · Unusual Amount · …) to narrow to a
                single alert type.
              </li>
              <li>
                Use the date filter bar to restrict by transaction date. Click{" "}
                <strong>Apply</strong> to search and <strong>Clear</strong> to reset.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Dismissing alerts</h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Every alert has a <strong>Dismiss</strong> button that removes it from the list
                immediately. For suspicious transactions this sets the &ldquo;not suspicious&rdquo;
                override; for pattern-based alerts it marks the alert as dismissed in the database.
              </li>
              <li>
                Suspicious rows also show a <strong>Never flag [merchant]</strong> button, which
                marks the merchant as safe and dismisses all its alerts at once.
              </li>
              <li>
                The list updates automatically as new transactions are enriched — no manual refresh
                needed.
              </li>
            </ul>
          </div>
        </section>

        <section id="forecast">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">Forecast</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              The <strong>Forecast</strong> page (Transactions → Forecast) projects your spending
              and cash flow forward using your transaction history. An AI summary appears at the top
              highlighting categories at risk of exceeding budget and months with a projected
              negative cash flow. The projections themselves use pure arithmetic on your data.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">
              End-of-month projections
            </h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Shows the current month&rsquo;s projected final spend per expense category, grouped
                into <strong>Fixed</strong> and <strong>Variable</strong> sub-sections.
              </li>
              <li>
                <strong>Fixed</strong> categories list each detected recurring charge (e.g. Rent,
                Netflix) under their category. Click a row to expand it and see the individual
                items. The projected amount is the sum of their detected monthly costs — no
                extrapolation.
              </li>
              <li>
                <strong>Variable</strong> categories use 70% current pace + 30% historical average
                (non-recurring only), falling back to pure linear when fewer than 2 prior months
                exist.
              </li>
              <li>
                Categories with a budget set show the limit and an over/under column. Rows that
                project over budget are highlighted in red.
              </li>
            </ul>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">
              3-month cash flow forecast
            </h3>
            <ul className="list-disc list-inside space-y-1">
              <li>
                Projects income and expenses for each of the next 3 calendar months using a bar
                chart plus collapsible detail rows. Each row header shows a{" "}
                <strong>fixed · variable</strong> expense breakdown at a glance.
              </li>
              <li>
                <strong>Fixed (recurring)</strong> items are detected from your transaction history
                and projected at their computed monthly cost. Income sources (payroll etc.) and
                expense commitments (rent, subscriptions etc.) appear under a <strong>Fixed</strong>{" "}
                sub-section when you expand a month row.
              </li>
              <li>
                <strong>Variable</strong> items use a 3-month trailing average per expense category,
                with recurring transactions excluded to avoid double-counting. They appear under a{" "}
                <strong>Variable</strong> sub-section in the expanded view.
              </li>
              <li>The cumulative net after all 3 months is shown below the chart.</li>
            </ul>
          </div>
        </section>

        <section id="simplefin">
          <h2 className="text-xl font-semibold text-gray-900 mb-3">SimpleFIN</h2>
          <div className="prose prose-sm text-gray-600 space-y-2">
            <p>
              SimpleFIN is an open protocol that lets you connect your bank accounts directly,
              eliminating the need to export and upload CSVs manually. Transactions are fetched
              automatically and enriched using the same AI pipeline as CSV imports.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Setup</h3>
            <ol className="list-decimal list-inside space-y-1">
              <li>
                Go to <strong>beta-bridge.simplefin.org</strong>, log in, and connect your bank.
                Copy the one-time <strong>Setup Token</strong>.
              </li>
              <li>
                Navigate to <strong>Manage → SimpleFIN</strong> and paste the token, then click{" "}
                <strong>Connect</strong>. The app exchanges the token for an Access URL and stores
                it securely. Once connected, the status indicator turns green and shows the last
                sync time.
              </li>
              <li>
                Click <strong>Sync Now</strong> to fetch the latest transactions. Subsequent syncs
                are incremental — only new transactions (since the last cursor) are imported.
              </li>
            </ol>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Sync progress</h3>
            <p>
              While a sync is running, a progress bar shows how many transactions have been enriched
              out of the total fetched. The sync runs as a background job; you can navigate away and
              return to check the status.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Linked Accounts</h3>
            <p>
              After the first sync, the Linked Accounts table shows each SimpleFIN account name, its
              matching local account (linked to the Accounts page), and the current balance reported
              by the bank. Accounts are matched by SimpleFIN ID on subsequent syncs; if no ID match
              is found, the app falls back to name matching and then creates a new account if
              needed.
            </p>
            <p>
              Each account has a <strong>Sync</strong> toggle. Disabling it prevents that
              account&apos;s transactions from being imported on future syncs — useful for excluding
              accounts you manage elsewhere.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">
              Automatic scheduled sync
            </h3>
            <p>
              When you connect SimpleFIN, automatic syncing is enabled by default and will run every
              12 hours in the background. You can see the next scheduled sync time, toggle auto-sync
              on or off, and change the interval (minimum 6 hours) using the controls in the
              Connection panel. Changing the interval takes effect immediately — the existing
              scheduled job is replaced. Disconnecting cancels the scheduled job automatically.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Sync history</h3>
            <p>
              The Sync History table lists every sync run with its date, status (complete /
              in-progress / failed), number of transactions imported, and number of duplicates
              skipped. For completed syncs that imported at least one transaction, a{" "}
              <strong>View transactions</strong> link navigates to the Transactions page
              pre-filtered to show only transactions from that sync. Each completed or failed sync
              also has a <strong>Re-enrich</strong> button that re-runs the AI enrichment pipeline
              on all transactions from that sync — useful after enrichment rule changes or to apply
              date extraction from descriptions.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Pending Transactions</h3>
            <p>
              Each sync also fetches unposted (pending) transactions from your bank. These appear in
              the transaction list with a <strong>pending</strong> badge. On the next sync, once a
              pending transaction settles, the badge is automatically removed and the transaction is
              marked as posted. You can filter to pending-only transactions using the{" "}
              <strong>Status</strong> dropdown in the advanced filters panel.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Deduplication</h3>
            <p>
              Each SimpleFIN transaction has a unique <code>id</code>. On every sync the app skips
              transactions whose <code>external_id</code> is already in the database, so re-syncing
              the same date range never creates duplicates.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Raw SimpleFIN data</h3>
            <p>
              Each sync stores the raw JSON returned by SimpleFIN for every account (balance,
              currency, org details, etc.) and every transaction. To inspect this data, open an
              account in <strong>Accounts</strong> and click the edit icon, then expand{" "}
              <strong>SimpleFIN raw data</strong> at the bottom of the modal. For transactions, open
              the detail panel in <strong>Transactions</strong> and expand{" "}
              <strong>SimpleFIN raw data</strong> near the bottom. Account raw data is refreshed on
              every sync; transaction raw data is set at import time.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Reset sync window</h3>
            <p>
              Clicking <strong>Reset sync window</strong> clears the stored sync cursor so the next
              sync re-downloads the last 6 months of transactions from SimpleFIN. Existing
              transactions are not deleted — duplicates are skipped automatically based on the
              transaction's unique ID.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Disconnecting</h3>
            <p>
              Clicking <strong>Disconnect</strong> removes the stored Access URL. Your existing
              transactions and accounts are not deleted.
            </p>
          </div>
        </section>

        <section id="debug">
          <h2 className="text-lg font-semibold text-gray-900 mb-3">Debug</h2>
          <div className="space-y-3 text-sm text-gray-700">
            <p>
              The <strong>API Usage Debug</strong> page (Manage → Debug) shows token counts and
              estimated API costs for both transaction enrichment and AI-generated summaries.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">Enrichment section</h3>
            <p>
              Shows per-import enrichment batch statistics broken into two sub-sections: CSV Imports
              and SimpleFIN Syncs. Click any row to expand it and see the individual batches,
              including row count, tokens, cost, status, and duration. SimpleFIN sync enrichment
              costs are tracked alongside CSV import costs and rolled into the overall totals. Costs
              use claude-sonnet-4-6 pricing: <strong>$3.00/MTok</strong> input and{" "}
              <strong>$15.00/MTok</strong> output.
            </p>
            <h3 className="text-sm font-semibold text-gray-800 mt-4 mb-1">AI Summaries section</h3>
            <p>
              Shows cached AI summaries grouped by period type (monthly, yearly, overview, etc.),
              with total and average token counts and estimated cost per call. Costs use
              claude-haiku-4-5 pricing: <strong>$0.80/MTok</strong> input and{" "}
              <strong>$4.00/MTok</strong> output. Only summaries generated after token tracking was
              enabled will have non-zero counts.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
