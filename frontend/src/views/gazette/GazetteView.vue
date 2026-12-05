<script setup>
import { ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import {
  FileSpreadsheet, Upload, CheckCircle2, AlertTriangle, FileText,
  Download, ArrowRight, RefreshCw, ShieldCheck
} from 'lucide-vue-next'

const selectedFile = ref(null)
const gazetteNoticeNo = ref('Vol. CXXIX - No. 170 (IEBC 2027)')
const previewData = ref(null)
const isPreviewing = ref(false)
const isCommitting = ref(false)
const error = ref('')
const commitSuccess = ref('')
const replaceExistingSeats = ref(true)
const supersedeMissing = ref(false)
const confirmPartialOverwrite = ref(false)
const auth = useAuthStore()
const withdrawPhrase = ref('')
const isWithdrawing = ref(false)

const handleFileSelect = (e) => {
  selectedFile.value = e.target.files[0] || null
  previewData.value = null
  commitSuccess.value = ''
  error.value = ''
}

const previewGazette = async () => {
  if (!selectedFile.value) return
  isPreviewing.value = true
  error.value = ''
  
  const formData = new FormData()
  formData.append('file', selectedFile.value)

  try {
    const res = await api.post('/gazette/preview', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    previewData.value = res.data
  } catch (err) {
    error.value = err.response?.data?.detail || 'Failed to parse gazette file.'
  } finally {
    isPreviewing.value = false
  }
}

const parsedRecords = () => previewData.value?.records?.length
  ? previewData.value.records
  : (previewData.value?.sample_records || [])

const needsPartialConfirm = () => supersedeMissing.value && parsedRecords().length > 0 && parsedRecords().length < 200

const recountPreview = () => {
  if (!previewData.value) return
  const rows = parsedRecords()
  previewData.value.count_mp = rows.filter((r) => r.category === 'MP').length
  previewData.value.count_woman_rep = rows.filter((r) => r.category === 'WOMAN_REP').length
  previewData.value.count_nominated = rows.filter((r) => r.category === 'NOMINATED').length
  previewData.value.total_parsed = rows.length
  previewData.value.is_counts_valid = (
    previewData.value.count_mp === 290
    && previewData.value.count_woman_rep === 47
    && previewData.value.count_nominated === 12
  )
}

const commitGazette = async () => {
  const items = parsedRecords()
  if (!items.length || !gazetteNoticeNo.value) return
  if (needsPartialConfirm() && !confirmPartialOverwrite.value) {
    error.value = 'This notice is smaller than a full House. Confirm that members not listed should be superseded.'
    return
  }
  isCommitting.value = true
  error.value = ''
  commitSuccess.value = ''

  try {
    const res = await api.post('/gazette/commit', {
      items,
      gazette_notice_no: gazetteNoticeNo.value,
      replace_existing_seats: replaceExistingSeats.value,
      supersede_missing: supersedeMissing.value,
      confirm_partial_overwrite: confirmPartialOverwrite.value
    })
    const data = res.data
    commitSuccess.value = `${data.message} Imported ${data.imported}, updated ${data.updated}, seats replaced ${data.replaced}, superseded ${data.superseded}. Active register: ${data.total_active}.`
    previewData.value = null
    selectedFile.value = null
  } catch (err) {
    error.value = err.response?.data?.detail || 'Failed to commit gazette records.'
  } finally {
    isCommitting.value = false
  }
}

const downloadTemplate = () => {
  window.location.href = '/api/v1/gazette/template'
}

const downloadExtracted = () => {
  const rows = parsedRecords()
  const header = ['Surname', 'Other Names', 'Constituency', 'County', 'Party', 'Category', 'National ID', 'Review']
  const lines = [header.join(',')]
  rows.forEach((row) => {
    const cells = [
      row.surname, row.other_names, row.constituency, row.county, row.party, row.category, row.national_id, row.review_notes
    ].map((value) => `"${String(value || '').replace(/"/g, '""')}"`)
    lines.push(cells.join(','))
  })
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'mors-gazette-extracted.csv'
  link.click()
  URL.revokeObjectURL(url)
}

const withdrawGazette = async () => {
  error.value = ''
  commitSuccess.value = ''
  isWithdrawing.value = true
  try {
    const res = await api.post('/gazette/withdraw', { confirmation: withdrawPhrase.value })
    commitSuccess.value = `${res.data.message} ${res.data.removed} members were removed.`
    previewData.value = null
    withdrawPhrase.value = ''
  } catch (err) {
    error.value = err.response?.data?.detail || 'The gazette could not be withdrawn.'
  } finally {
    isWithdrawing.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
      <div>
        <div class="text-[11px] font-bold text-parliament-gold uppercase tracking-wider">Stage 1 · Gazette Processing</div>
        <h1 class="text-xl font-extrabold text-slate-900 tracking-tight">IEBC Gazette Notice Ingestion & Validation</h1>
      </div>
      <button 
        @click="downloadTemplate" 
        class="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-black text-white text-xs font-bold flex items-center space-x-2 shadow-sm"
      >
        <Download class="w-4 h-4 text-parliament-gold" />
        <span>Download Excel Template</span>
      </button>
    </div>

    <!-- Upload Card -->
    <div class="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4">
      <h3 class="text-sm font-bold text-slate-900">Upload Gazette Notice Document</h3>
      <p class="text-xs text-slate-600">
        Upload the official IEBC Gazette Notice in <strong>PDF</strong>, <strong>Excel (.xlsx)</strong>, or <strong>CSV</strong> format. The reader keeps the member table, including a National ID column when the notice has one, and skips the legal preamble. Review every row before import. A scanned picture-only PDF cannot be read; download the extracted list, correct it in Excel, and upload that file.
      </p>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
        <div>
          <label class="block text-xs font-bold text-slate-700 mb-1">Gazette Notice Number / Title</label>
          <input 
            type="text" 
            v-model="gazetteNoticeNo"
            placeholder="e.g. Vol. CXXIX - No. 170" 
            class="w-full px-3 py-2 text-xs border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green"
          />
        </div>

        <div>
          <label class="block text-xs font-bold text-slate-700 mb-1">Select Notice File</label>
          <input 
            type="file" 
            @change="handleFileSelect"
            accept=".xlsx,.xls,.csv,.pdf"
            class="w-full text-xs text-slate-600 file:mr-2 file:py-2 file:px-3 file:rounded-xl file:border-0 file:bg-slate-800 file:text-white file:font-semibold hover:file:bg-slate-900 cursor-pointer"
          />
        </div>
      </div>

      <div class="pt-2 flex justify-end">
        <button 
          @click="previewGazette"
          :disabled="!selectedFile || isPreviewing"
          class="px-5 py-2 rounded-xl bg-parliament-green hover:bg-parliament-green-dark text-white font-bold text-xs shadow-md transition-all flex items-center space-x-1.5 disabled:opacity-50"
        >
          <RefreshCw v-if="isPreviewing" class="w-3.5 h-3.5 animate-spin" />
          <span>{{ isPreviewing ? 'Analyzing Document...' : 'Parse & Validate Notice' }}</span>
        </button>
      </div>
    </div>

    <!-- Error / Success messages -->
    <div v-if="error" class="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center space-x-2">
      <AlertTriangle class="w-4 h-4 text-red-500 flex-shrink-0" />
      <span>{{ error }}</span>
    </div>
    <div v-if="commitSuccess" class="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center space-x-2">
      <CheckCircle2 class="w-4 h-4 text-emerald-600 flex-shrink-0" />
      <span>{{ commitSuccess }}</span>
    </div>

    <!-- Preview & Count Validation Screen -->
    <div v-if="previewData" class="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-6">
      
      <!-- Seat Target Verification Table -->
      <div>
        <h3 class="flex flex-col gap-2 border-b border-slate-100 pb-2 text-sm font-bold text-slate-900 sm:flex-row sm:items-center sm:justify-between">
          <span>Constitutional Seat Count Audit (290 / 47 / 12)</span>
          <span 
            class="text-xs px-2.5 py-0.5 rounded-full font-bold"
            :class="previewData.is_counts_valid ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'"
          >
            {{ previewData.is_counts_valid ? '✓ Complete & Balanced' : '⚠️ Discrepancy Flagged' }}
          </span>
        </h3>

        <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-4 text-xs">
          <div class="p-4 rounded-xl border" :class="previewData.count_mp === 290 ? 'bg-emerald-50/50 border-emerald-200' : 'bg-amber-50/50 border-amber-200'">
            <div class="text-slate-500 font-bold uppercase text-[10px]">Constituency MPs</div>
            <div class="text-2xl font-black text-slate-900 mt-1">{{ previewData.count_mp }} <span class="text-xs text-slate-400 font-normal">/ 290 Target</span></div>
            <div class="text-[11px] mt-1" :class="previewData.count_mp === 290 ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold'">
              {{ previewData.count_mp === 290 ? 'All 290 Constituencies Parsed' : `Difference: ${previewData.count_mp - 290}` }}
            </div>
          </div>

          <div class="p-4 rounded-xl border" :class="previewData.count_woman_rep === 47 ? 'bg-emerald-50/50 border-emerald-200' : 'bg-amber-50/50 border-amber-200'">
            <div class="text-slate-500 font-bold uppercase text-[10px]">County Woman Reps</div>
            <div class="text-2xl font-black text-slate-900 mt-1">{{ previewData.count_woman_rep }} <span class="text-xs text-slate-400 font-normal">/ 47 Target</span></div>
            <div class="text-[11px] mt-1" :class="previewData.count_woman_rep === 47 ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold'">
              {{ previewData.count_woman_rep === 47 ? 'All 47 Counties Accounted' : `Difference: ${previewData.count_woman_rep - 47}` }}
            </div>
          </div>

          <div class="p-4 rounded-xl border" :class="previewData.count_nominated === 12 ? 'bg-emerald-50/50 border-emerald-200' : 'bg-amber-50/50 border-amber-200'">
            <div class="text-slate-500 font-bold uppercase text-[10px]">Nominated Members</div>
            <div class="text-2xl font-black text-slate-900 mt-1">{{ previewData.count_nominated }} <span class="text-xs text-slate-400 font-normal">/ 12 Target</span></div>
            <div class="text-[11px] mt-1" :class="previewData.count_nominated === 12 ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold'">
              {{ previewData.count_nominated === 12 ? 'All 12 Party Slots Filled' : `Difference: ${previewData.count_nominated - 12}` }}
            </div>
          </div>
        </div>

        <div v-if="previewData.warnings?.length" class="mt-4 p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
          <div class="font-bold">Notice Warnings:</div>
          <ul class="list-disc list-inside">
            <li v-for="(w, idx) in previewData.warnings" :key="idx">{{ w }}</li>
          </ul>
        </div>
      </div>

      <!-- Sample Extracted Records Grid -->
      <div>
        <div class="mb-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <h4 class="text-xs font-bold text-slate-800 uppercase tracking-wider">
            Extracted members ({{ previewData.total_parsed }}). Correct a name, category or National ID before import.
          </h4>
          <button type="button" @click="downloadExtracted" class="rounded-lg border border-slate-300 px-3 py-1.5 text-[11px] font-bold text-slate-700">
            Download extracted list
          </button>
        </div>
        <div class="border border-slate-200 rounded-xl overflow-auto max-h-96">
          <table class="stack-table w-full text-left text-xs divide-y divide-slate-100">
            <thead class="bg-slate-50 text-slate-600 font-bold sticky top-0">
              <tr>
                <th class="py-2.5 px-3">Surname</th>
                <th class="py-2.5 px-3">Other Names</th>
                <th class="py-2.5 px-3">National ID</th>
                <th class="py-2.5 px-3">Category</th>
                <th class="py-2.5 px-3">County</th>
                <th class="py-2.5 px-3">Constituency</th>
                <th class="py-2.5 px-3">Party</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 text-slate-700">
              <tr v-for="(rec, idx) in (previewData.records || previewData.sample_records)" :key="idx" class="hover:bg-slate-50" :class="rec.review_notes ? 'bg-amber-50/70' : ''">
                <td class="stack-title py-2 px-3 font-bold text-slate-900">
                  <input v-model="rec.surname" class="w-full rounded-lg border bg-white px-2 py-1 text-[11px] font-bold" />
                </td>
                <td class="py-2 px-3" data-label="Other names">
                  <input v-model="rec.other_names" class="w-full rounded-lg border bg-white px-2 py-1 text-[11px]" />
                </td>
                <td class="py-2 px-3" data-label="National ID">
                  <input v-model="rec.national_id" class="w-full rounded-lg border bg-white px-2 py-1 font-mono text-[11px]" placeholder="Required for online onboarding" />
                  <div v-if="rec.review_notes" class="mt-1 text-[10px] font-semibold text-amber-800">{{ rec.review_notes }}</div>
                </td>
                <td class="py-2 px-3" data-label="Category">
                  <select v-model="rec.category" @change="recountPreview" class="max-w-full rounded-lg border bg-white px-2 py-1 text-[11px] font-bold">
                    <option value="MP">MP</option>
                    <option value="WOMAN_REP">WOMAN_REP</option>
                    <option value="NOMINATED">NOMINATED</option>
                  </select>
                </td>
                <td class="py-2 px-3" data-label="County">{{ rec.county || '—' }}</td>
                <td class="py-2 px-3" data-label="Constituency">{{ rec.constituency || '—' }}</td>
                <td class="py-2 px-3 font-medium" data-label="Party">{{ rec.party }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Overwrite options -->
      <div class="space-y-2 text-xs">
        <label class="flex items-start space-x-2.5 p-3 rounded-xl border border-slate-200 cursor-pointer">
          <input type="checkbox" v-model="replaceExistingSeats" class="mt-0.5" />
          <span>
            <span class="font-bold text-slate-900 block">Overwrite matching seats</span>
            <span class="text-slate-500">The uploaded notice replaces gazette particulars for the same constituency, county or nominated member. The same person keeps biodata already captured. A different person on that seat supersedes the previous holder.</span>
          </span>
        </label>
        <label class="flex items-start space-x-2.5 p-3 rounded-xl border border-amber-200 bg-amber-50/60 cursor-pointer">
          <input type="checkbox" v-model="supersedeMissing" class="mt-0.5" />
          <span>
            <span class="font-bold text-slate-900 block">Supersede members who are not in this notice</span>
            <span class="text-slate-600">Use this when the file is the full new gazette and everyone left off it should leave the active register. Records are kept; they are not deleted.</span>
          </span>
        </label>
        <label v-if="needsPartialConfirm()" class="flex items-start space-x-2.5 p-3 rounded-xl border border-red-200 bg-red-50 cursor-pointer">
          <input type="checkbox" v-model="confirmPartialOverwrite" class="mt-0.5" />
          <span>
            <span class="font-bold text-red-900 block">Confirm partial overwrite</span>
            <span class="text-red-800">This notice has fewer than 200 members. Confirm that the rest of the active register should be marked superseded.</span>
          </span>
        </label>
      </div>

      <!-- Commit Action -->
      <div class="pt-4 border-t border-slate-100 flex flex-col sm:flex-row items-center justify-between gap-3">
        <div class="text-xs text-slate-500">
          {{ previewData.total_parsed }} members will be written. Upload the same notice again to overwrite these seats.
        </div>
        <button 
          @click="commitGazette"
          :disabled="isCommitting || !(previewData.records || previewData.sample_records || []).length"
          class="flex w-full items-center justify-center space-x-1.5 rounded-xl bg-parliament-green px-6 py-2.5 text-xs font-bold text-white shadow-md transition-all hover:bg-parliament-green-dark disabled:opacity-50 sm:w-auto"
        >
          <RefreshCw v-if="isCommitting" class="w-3.5 h-3.5 animate-spin" />
          <span>{{ isCommitting ? 'Overwriting official register...' : 'Upload and overwrite gazette' }}</span>
        </button>
      </div>

    </div>

    <div v-if="auth.unit === 'SYSTEM_ADMIN'" class="rounded-2xl border border-red-200 bg-red-50 p-5 text-xs">
      <h3 class="text-sm font-bold text-red-900">Withdraw the gazette</h3>
      <p class="mt-1 text-red-800">This removes every member from the register. Staff accounts stay. Type WITHDRAW GAZETTE to confirm.</p>
      <div class="mt-3 flex flex-col gap-2 sm:flex-row">
        <input v-model="withdrawPhrase" type="text" placeholder="WITHDRAW GAZETTE" class="w-full rounded-xl border border-red-200 px-3 py-2" />
        <button type="button" :disabled="isWithdrawing" @click="withdrawGazette" class="rounded-xl bg-red-700 px-4 py-2 font-bold text-white disabled:opacity-50">
          {{ isWithdrawing ? 'Clearing...' : 'Clear the member list' }}
        </button>
      </div>
    </div>

  </div>
</template>
