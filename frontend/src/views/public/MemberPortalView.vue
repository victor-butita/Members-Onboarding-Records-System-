<script setup>
import { ref, onMounted, computed } from 'vue'
import api from '@/services/api'
import {
  Search, User, ShieldCheck, CheckCircle2, AlertCircle,
  Upload, FileText, Printer, ArrowRight, ArrowLeft, RefreshCw, Phone, Mail
} from 'lucide-vue-next'

const currentStep = ref(1) // 1: Search, 2: Biodata, 3: Uploads, 4: Confirmation
const searchQuery = ref('')
const searchResults = ref([])
const isSearching = ref(false)
const selectedMember = ref(null)
const identityTarget = ref(null)
const idEntry = ref('')
const isVerifying = ref(false)
const verificationToken = ref('')
let searchTimer = null

const portalStatus = ref({
  is_open: true,
  closing_date: '',
  parliament_term: '14th Parliament of Kenya',
  help_desk_email: 'mors.support@parliament.go.ke',
  help_desk_phone: '+254 (0)20 284 8000'
})

// Form Data
const formData = ref({
  gender: 'MALE',
  date_of_birth: '',
  national_id: '',
  phone: '',
  email: '',
  kra_pin: '',
  postal_address: '',
  qualifications: '',
  pa_name: '',
  pa_phone: '',
  pa_email: '',
  next_of_kin_name: '',
  next_of_kin_relation: 'Personal Assistant',
  next_of_kin_phone: '',
  next_of_kin_email: '',
  spam_honeypot: '' // Spam prevention
})

// Files
const idDocFile = ref(null)
const iebcCertFile = ref(null)
const photoFile = ref(null)
const photoPreviewUrl = ref(null)

const submissionResult = ref(null)
const errorMessage = ref('')
const isSubmitting = ref(false)

onMounted(async () => {
  try {
    const res = await api.get('/portal/status')
    portalStatus.value = res.data
  } catch (err) {
    console.error('Failed to load portal status', err)
  }
})

const searchGazette = () => {
  clearTimeout(searchTimer)
  identityTarget.value = null
  if (!searchQuery.value || searchQuery.value.trim().length < 3) {
    searchResults.value = []
    return
  }
  searchTimer = setTimeout(runSearch, 350)
}

const runSearch = async () => {
  isSearching.value = true
  errorMessage.value = ''
  try {
    const res = await api.get(`/portal/search?q=${encodeURIComponent(searchQuery.value.trim())}`)
    searchResults.value = res.data
  } catch (err) {
    errorMessage.value = err.response?.data?.detail || 'Failed to search gazette records.'
    searchResults.value = []
  } finally {
    isSearching.value = false
  }
}

const chooseMember = (item) => {
  if (item.already_submitted || (item.is_submission_locked && !item.correction_open && !item.reopened_for_correction)) {
    errorMessage.value = 'This record has already been submitted. Contact the Registration Desk if you need a correction.'
    identityTarget.value = null
    return
  }
  identityTarget.value = item
  idEntry.value = ''
  errorMessage.value = ''
}

const confirmIdentity = async () => {
  if (!identityTarget.value || !idEntry.value.trim()) return
  isVerifying.value = true
  errorMessage.value = ''
  try {
    const verified = await api.post('/portal/verify', {
      member_id: identityTarget.value.id,
      national_id: idEntry.value.trim()
    })
    verificationToken.value = verified.data.verification_token
    const res = await api.get(`/portal/member/${identityTarget.value.id}`, {
      params: { verification_token: verificationToken.value }
    })
    selectedMember.value = res.data
    formData.value.gender = res.data.gender || 'MALE'
    formData.value.date_of_birth = res.data.date_of_birth || ''
    formData.value.national_id = idEntry.value.trim()
    formData.value.phone = res.data.phone || ''
    formData.value.email = res.data.email || ''
    formData.value.kra_pin = res.data.kra_pin || ''
    formData.value.postal_address = res.data.postal_address || ''
    formData.value.qualifications = res.data.qualifications || ''
    formData.value.pa_name = res.data.pa_name || ''
    formData.value.pa_phone = res.data.pa_phone || ''
    formData.value.pa_email = res.data.pa_email || ''
    formData.value.next_of_kin_name = formData.value.pa_name
    formData.value.next_of_kin_relation = 'Personal Assistant'
    formData.value.next_of_kin_phone = formData.value.pa_phone
    formData.value.next_of_kin_email = formData.value.pa_email
    currentStep.value = 2
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    verificationToken.value = ''
    errorMessage.value = err.response?.data?.detail || 'The National ID could not be confirmed.'
  } finally {
    isVerifying.value = false
  }
}

const handlePhotoChange = (e) => {
  const file = e.target.files[0]
  if (file) {
    photoFile.value = file
    photoPreviewUrl.value = URL.createObjectURL(file)
  }
}

const handleIdDocChange = (e) => {
  idDocFile.value = e.target.files[0] || null
}

const handleIebcCertChange = (e) => {
  iebcCertFile.value = e.target.files[0] || null
}

const submitOnboarding = async () => {
  errorMessage.value = ''
  isSubmitting.value = true

  const data = new FormData()
  data.append('member_id', selectedMember.value.id)
  data.append('gender', formData.value.gender)
  data.append('date_of_birth', formData.value.date_of_birth)
  data.append('national_id', formData.value.national_id)
  data.append('phone', formData.value.phone)
  data.append('email', formData.value.email)
  data.append('kra_pin', formData.value.kra_pin)
  data.append('postal_address', formData.value.postal_address)
  if (formData.value.qualifications) data.append('qualifications', formData.value.qualifications)
  
  // Personal Assistant / Next of Kin parameters
  const paName = formData.value.pa_name || formData.value.next_of_kin_name
  const paPhone = formData.value.pa_phone || formData.value.next_of_kin_phone
  const paEmail = formData.value.pa_email || formData.value.next_of_kin_email
  
  data.append('pa_name', paName)
  data.append('pa_phone', paPhone)
  if (paEmail) data.append('pa_email', paEmail)
  data.append('next_of_kin_name', paName)
  data.append('next_of_kin_relation', 'Personal Assistant')
  data.append('next_of_kin_phone', paPhone)
  if (paEmail) data.append('next_of_kin_email', paEmail)
  
  if (formData.value.spam_honeypot) data.append('spam_honeypot', formData.value.spam_honeypot)
  data.append('verification_token', verificationToken.value)

  if (idDocFile.value) data.append('id_document', idDocFile.value)
  if (iebcCertFile.value) data.append('iebc_cert', iebcCertFile.value)
  if (photoFile.value) data.append('passport_photo', photoFile.value)

  try {
    const res = await api.post('/portal/submit', data, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    submissionResult.value = res.data
    currentStep.value = 4
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    errorMessage.value = err.response?.data?.detail || 'Submission failed. Please verify your entries.'
  } finally {
    isSubmitting.value = false
  }
}

const printReferenceSlip = () => {
  window.print()
}

const restartForm = () => {
  currentStep.value = 1
  selectedMember.value = null
  identityTarget.value = null
  idEntry.value = ''
  verificationToken.value = ''
  searchQuery.value = ''
  searchResults.value = []
  submissionResult.value = null
}
</script>

<template>
  <div class="min-h-screen bg-slate-50 flex flex-col font-sans">
    
    <!-- Top Bar with Official Emblem -->
    <header class="bg-parliament-green text-white border-b-4 border-parliament-gold shadow-md no-print">
      <div class="max-w-5xl mx-auto px-4 py-4 flex flex-col sm:flex-row items-center justify-between gap-3">
        <div class="flex items-center space-x-3 text-center sm:text-left">
          <img
            src="/brand/national-assembly-logo.png"
            alt="The National Assembly of the Republic of Kenya"
            class="h-16 w-auto object-contain"
          />
          <div>
            <div class="text-[11px] font-extrabold text-parliament-gold tracking-widest uppercase">Republic of Kenya</div>
            <h1 class="font-serif text-lg leading-tight">The National Assembly</h1>
            <p class="text-xs text-emerald-100">Members' Onboarding & Records</p>
          </div>
        </div>

        <div class="flex items-center space-x-3 text-xs">
          <div class="px-3 py-1 rounded-full bg-emerald-900/60 border border-emerald-700/50 text-emerald-100 flex items-center space-x-1.5">
            <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
            <span>14th Parliament Portal</span>
          </div>
          <router-link to="/login" class="text-xs text-parliament-gold hover:underline font-semibold">
            Staff Sign In &rarr;
          </router-link>
        </div>
      </div>
    </header>

    <!-- Main Container -->
    <main class="flex-1 max-w-4xl w-full mx-auto p-4 sm:p-6 lg:p-8">
      
      <!-- Stepper Header (Only when active) -->
      <div v-if="currentStep < 4" class="mb-8 no-print">
        <div class="flex items-center justify-between relative max-w-xl mx-auto">
          <!-- Step 1 -->
          <div class="flex flex-col items-center relative z-10">
            <div 
              class="w-8 h-8 rounded-full flex items-center justify-center font-bold text-xs transition-all"
              :class="currentStep >= 1 ? 'bg-parliament-green text-white ring-4 ring-emerald-100' : 'bg-slate-200 text-slate-500'"
            >1</div>
            <span class="text-[11px] font-bold mt-1 text-slate-700">Find Name</span>
          </div>
          <div class="flex-1 h-0.5 bg-slate-200 -mt-4 mx-2" :class="{'bg-parliament-green': currentStep >= 2}"></div>
          
          <!-- Step 2 -->
          <div class="flex flex-col items-center relative z-10">
            <div 
              class="w-8 h-8 rounded-full flex items-center justify-center font-bold text-xs transition-all"
              :class="currentStep >= 2 ? 'bg-parliament-green text-white ring-4 ring-emerald-100' : 'bg-slate-200 text-slate-500'"
            >2</div>
            <span class="text-[11px] font-bold mt-1 text-slate-700">Biodata</span>
          </div>
          <div class="flex-1 h-0.5 bg-slate-200 -mt-4 mx-2" :class="{'bg-parliament-green': currentStep >= 3}"></div>

          <!-- Step 3 -->
          <div class="flex flex-col items-center relative z-10">
            <div 
              class="w-8 h-8 rounded-full flex items-center justify-center font-bold text-xs transition-all"
              :class="currentStep >= 3 ? 'bg-parliament-green text-white ring-4 ring-emerald-100' : 'bg-slate-200 text-slate-500'"
            >3</div>
            <span class="text-[11px] font-bold mt-1 text-slate-700">Documents</span>
          </div>
        </div>
      </div>

      <!-- Error Alert -->
      <div v-if="errorMessage" class="mb-6 p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-start space-x-2 no-print">
        <AlertCircle class="w-4 h-4 text-red-500 mt-0.5 flex-shrink-0" />
        <span>{{ errorMessage }}</span>
      </div>

      <!-- STEP 1: Search Gazette Name -->
      <div v-if="currentStep === 1" class="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-card">
        <div class="border-b border-[#efe8d8] bg-[#fbf8f1] px-6 py-8 text-center sm:px-10">
          <img
            src="/brand/national-assembly-logo.png"
            alt=""
            class="mx-auto mb-4 h-24 w-auto object-contain"
          />
          <div class="text-[11px] font-semibold uppercase tracking-[0.18em] text-parliament-gold-dark">14th Parliament</div>
          <h2 class="mt-1 font-serif text-2xl text-slate-900 sm:text-3xl">Find your gazette name</h2>
          <p class="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-600">
            Search the name exactly as it appears in the IEBC gazette notice. You will then confirm your National ID before any personal details are collected.
          </p>
        </div>

        <div class="px-6 py-6 sm:px-10">
        <div class="mx-auto max-w-xl">
          <div class="relative flex items-center">
            <input 
              type="text" 
              v-model="searchQuery"
              @input="searchGazette"
              placeholder="Search by surname or full name (at least 3 letters)"
              class="w-full pl-10 pr-4 py-3 text-sm border-2 border-slate-200 rounded-xl focus:border-parliament-green focus:ring-2 focus:ring-emerald-100 outline-none text-slate-900"
            />
            <Search class="w-5 h-5 text-slate-400 absolute left-3" />
            <button 
              v-if="searchQuery" 
              @click="searchQuery = ''; searchResults = []; identityTarget = null"
              class="text-xs text-slate-400 hover:text-slate-600 absolute right-3 font-semibold"
            >Clear</button>
          </div>

          <!-- Live Results list -->
          <div v-if="searchResults.length > 0" class="mt-4 border border-slate-200 rounded-xl divide-y divide-slate-100 overflow-hidden shadow-sm">
            <div 
              v-for="item in searchResults" 
              :key="item.id"
              @click="chooseMember(item)"
              class="flex cursor-pointer items-center justify-between gap-3 p-4 transition-colors hover:bg-emerald-50/60"
            >
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2 text-sm font-bold text-slate-900">
                  <span>Hon. {{ item.full_name }}</span>
                  <span 
                    class="text-[10px] font-bold px-2 py-0.5 rounded-full"
                    :class="{
                      'bg-emerald-100 text-emerald-800': item.category === 'MP',
                      'bg-purple-100 text-purple-800': item.category === 'WOMAN_REP',
                      'bg-blue-100 text-blue-800': item.category === 'NOMINATED'
                    }"
                  >
                    {{ item.category.replace('_', ' ') }}
                  </span>
                </div>
                <div class="text-xs text-slate-500 mt-1 flex flex-wrap gap-x-3">
                  <span v-if="item.constituency"><strong>Constituency:</strong> {{ item.constituency }}</span>
                  <span v-if="item.county"><strong>County:</strong> {{ item.county }}</span>
                  <span><strong>Party:</strong> {{ item.party }}</span>
                </div>
              </div>
              <ArrowRight class="w-4 h-4 text-parliament-green flex-shrink-0 ml-2" />
            </div>
          </div>

          <form v-if="identityTarget" class="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-left" @submit.prevent="confirmIdentity">
            <div class="text-sm font-bold text-slate-900">Confirm you are Hon. {{ identityTarget.full_name }}</div>
            <p class="mt-1 text-xs leading-relaxed text-slate-600">
              Enter the National ID number on your identity card. It is checked against the gazette record before the onboarding form opens. The number is not shown in the search results.
            </p>
            <div class="mt-3 flex flex-col gap-2 sm:flex-row">
              <input
                v-model="idEntry"
                type="text"
                inputmode="numeric"
                autocomplete="off"
                required
                placeholder="National ID number"
                class="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-parliament-green"
              />
              <button
                type="submit"
                :disabled="isVerifying"
                class="rounded-xl bg-parliament-green px-4 py-2 text-xs font-bold text-white disabled:opacity-50"
              >
                {{ isVerifying ? 'Checking...' : 'Confirm identity' }}
              </button>
            </div>
          </form>

          <div v-else-if="searchQuery && !isSearching && searchResults.length === 0" class="mt-4 p-4 rounded-xl bg-slate-50 border text-center text-xs text-slate-500">
            No matching gazetted member found. Please verify spelling against the gazette notice or contact the Clerk's Office.
          </div>
        </div>

        <div class="mt-6 grid gap-3 sm:grid-cols-3 text-xs">
          <div class="rounded-2xl border border-slate-200 bg-slate-50 p-3">
            <div class="font-semibold text-slate-900">1. Gazette name</div>
            <p class="mt-1 text-slate-500">County, constituency and party stay as published.</p>
          </div>
          <div class="rounded-2xl border border-slate-200 bg-slate-50 p-3">
            <div class="font-semibold text-slate-900">2. National ID</div>
            <p class="mt-1 text-slate-500">The number must match the gazette record for that name.</p>
          </div>
          <div class="rounded-2xl border border-amber-200 bg-amber-50 p-3">
            <div class="font-semibold text-amber-950">3. Notice</div>
            <p class="mt-1 text-amber-900">Physical verification of documents is mandatory.</p>
          </div>
        </div>
        </div>
      </div>

      <!-- STEP 2: Biodata Form -->
      <div v-if="currentStep === 2" class="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 sm:p-8">
        
        <!-- Prefilled Gazette Banner (Read Only) -->
        <div class="mb-6 p-4 rounded-xl bg-emerald-50/70 border border-emerald-200">
          <div class="text-[11px] font-bold text-emerald-800 uppercase tracking-wider mb-2 flex items-center space-x-1">
            <CheckCircle2 class="w-3.5 h-3.5 text-emerald-600" />
            <span>Official IEBC Gazette Details (Locked & Verified)</span>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <div>
              <span class="text-slate-500 block">Full Gazette Name:</span>
              <span class="font-bold text-slate-900 text-sm">Hon. {{ selectedMember.full_name }}</span>
            </div>
            <div>
              <span class="text-slate-500 block">Category:</span>
              <span class="font-bold text-slate-900">{{ selectedMember.category.replace('_', ' ') }}</span>
            </div>
            <div>
              <span class="text-slate-500 block">Political Party:</span>
              <span class="font-bold text-slate-900">{{ selectedMember.party }}</span>
            </div>
            <div v-if="selectedMember.county">
              <span class="text-slate-500 block">County:</span>
              <span class="font-bold text-slate-900">{{ selectedMember.county }}</span>
            </div>
            <div v-if="selectedMember.constituency">
              <span class="text-slate-500 block">Constituency:</span>
              <span class="font-bold text-slate-900">{{ selectedMember.constituency }}</span>
            </div>
          </div>
        </div>

        <form @submit.prevent="currentStep = 3" class="space-y-6 text-xs">
          <!-- Honeypot anti-spam field -->
          <input type="text" v-model="formData.spam_honeypot" class="hidden" tabindex="-1" autocomplete="off" />

          <div>
            <h3 class="text-sm font-bold text-slate-900 pb-2 border-b border-slate-100 mb-4">1. Personal Biodata</h3>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label class="block font-semibold text-slate-700 mb-1">Gender *</label>
                <select v-model="formData.gender" required class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green">
                  <option value="MALE">Male</option>
                  <option value="FEMALE">Female</option>
                </select>
              </div>

              <div>
                <label class="block font-semibold text-slate-700 mb-1">Date of Birth *</label>
                <input type="date" v-model="formData.date_of_birth" required class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>

              <div>
                <label class="block font-semibold text-slate-700 mb-1">National ID / Valid Passport Number *</label>
                <input type="text" v-model="formData.national_id" readonly required class="w-full px-3 py-2 border rounded-xl bg-slate-50 font-mono outline-none" />
                <p class="mt-1 text-[10px] text-slate-500">Confirmed against the gazetted record.</p>
              </div>

              <div>
                <label class="block font-semibold text-slate-700 mb-1">KRA PIN Number *</label>
                <input type="text" v-model="formData.kra_pin" required placeholder="e.g. A012345678K" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green uppercase" />
              </div>

              <div>
                <label class="block font-semibold text-slate-700 mb-1">Mobile Phone Number *</label>
                <input type="tel" v-model="formData.phone" required placeholder="e.g. +254 712 345 678" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>

              <div>
                <label class="block font-semibold text-slate-700 mb-1">Email Address *</label>
                <input type="email" v-model="formData.email" required placeholder="e.g. member@domain.com" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>

              <div class="sm:col-span-2">
                <label class="block font-semibold text-slate-700 mb-1">Postal Address *</label>
                <input type="text" v-model="formData.postal_address" required placeholder="e.g. P.O. Box 41842-00100, Nairobi" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>

              <div class="sm:col-span-2">
                <label class="block font-semibold text-slate-700 mb-1">Highest Academic & Professional Qualifications</label>
                <textarea v-model="formData.qualifications" rows="2" placeholder="e.g. Master of Laws (LLM), Bachelor of Arts, CPA(K)" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green"></textarea>
              </div>
            </div>
          </div>

          <div>
            <div class="mb-4 flex flex-col gap-1 border-b border-slate-100 pb-2 sm:flex-row sm:items-center sm:justify-between">
              <h3 class="text-sm font-bold text-slate-900">2. Personal Assistant Information</h3>
              <span class="text-[11px] font-medium text-slate-500">Designated liaison for onboarding coordination</span>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label class="block font-semibold text-slate-700 mb-1">Full Name of Personal Assistant *</label>
                <input type="text" v-model="formData.pa_name" required placeholder="e.g. Grace Wanjiku" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>

              <div>
                <label class="block font-semibold text-slate-700 mb-1">Personal Assistant Phone Number *</label>
                <input type="tel" v-model="formData.pa_phone" required placeholder="e.g. +254 700 000 000" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>

              <div class="sm:col-span-2">
                <label class="block font-semibold text-slate-700 mb-1">Personal Assistant Email Address</label>
                <input type="email" v-model="formData.pa_email" placeholder="e.g. pa@example.com" class="w-full px-3 py-2 border rounded-xl outline-none focus:ring-2 focus:ring-parliament-green" />
              </div>
            </div>
          </div>

          <div class="flex flex-col-reverse gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:justify-between">
            <button 
              type="button" 
              @click="currentStep = 1" 
              class="flex w-full items-center justify-center space-x-1.5 rounded-xl border border-slate-200 px-5 py-2.5 font-bold text-slate-700 hover:bg-slate-50 sm:w-auto"
            >
              <ArrowLeft class="w-4 h-4" />
              <span>Back</span>
            </button>
            <button 
              type="submit" 
              class="flex w-full items-center justify-center space-x-1.5 rounded-xl bg-parliament-green px-6 py-2.5 font-bold text-white shadow-md hover:bg-parliament-green-dark sm:w-auto"
            >
              <span>Next: Document Scans</span>
              <ArrowRight class="w-4 h-4" />
            </button>
          </div>
        </form>
      </div>

      <!-- STEP 3: Document Uploads -->
      <div v-if="currentStep === 3" class="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 sm:p-8">
        <div class="mb-6">
          <div class="flex items-center space-x-2">
            <h2 class="text-lg font-extrabold text-slate-900">Upload Documents</h2>
            <span class="px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold">Optional</span>
          </div>
          <p class="text-xs text-slate-600 mt-1">
            Uploading digital scans is optional if you have not scanned them yet. You may complete your registration now and present physical original documents at the Registration Desk.
          </p>
        </div>

        <div class="space-y-6 text-xs">
          <!-- 1. Passport Photo -->
          <div class="p-4 rounded-xl border-2 border-dashed border-slate-200 hover:border-parliament-green transition-colors">
            <div class="flex flex-col sm:flex-row items-center gap-4">
              <div class="w-24 h-28 bg-slate-100 rounded-lg border flex items-center justify-center overflow-hidden flex-shrink-0">
                <img v-if="photoPreviewUrl" :src="photoPreviewUrl" class="w-full h-full object-cover" />
                <User v-else class="w-10 h-10 text-slate-400" />
              </div>
              <div class="flex-1 text-center sm:text-left">
                <div class="flex items-center space-x-2 mb-1">
                  <label class="block font-bold text-slate-900 text-sm">1. Passport Photograph</label>
                  <span class="text-[10px] text-slate-400 font-semibold">(Optional)</span>
                </div>
                <p class="text-slate-500 mb-2">Clear colour photograph with a plain white background (or captured at Media Relations desk).</p>
                <input type="file" @change="handlePhotoChange" accept="image/png,image/jpeg" class="w-full max-w-full cursor-pointer text-xs text-slate-600 file:mr-2 file:rounded-lg file:border-0 file:bg-parliament-green file:px-3 file:py-1.5 file:font-semibold file:text-white hover:file:bg-parliament-green-dark" />
              </div>
            </div>
          </div>

          <!-- 2. National ID Scan -->
          <div class="p-4 rounded-xl border border-slate-200">
            <div class="flex items-center space-x-2 mb-1">
              <label class="block font-bold text-slate-900 text-sm">2. Scanned National ID or Valid Passport</label>
              <span class="text-[10px] text-slate-400 font-semibold">(Optional)</span>
            </div>
            <p class="text-slate-500 mb-2">PDF, JPG, or PNG up to 5 MB (or verify original document at desk).</p>
            <input type="file" @change="handleIdDocChange" accept=".pdf,image/png,image/jpeg" class="w-full max-w-full cursor-pointer text-xs text-slate-600 file:mr-2 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:font-semibold file:text-white hover:file:bg-slate-900" />
          </div>

          <!-- 3. IEBC Certificate Scan -->
          <div class="p-4 rounded-xl border border-slate-200">
            <div class="flex items-center space-x-2 mb-1">
              <label class="block font-bold text-slate-900 text-sm">3. Scanned IEBC Certificate of Election / Nomination</label>
              <span class="text-[10px] text-slate-400 font-semibold">(Optional)</span>
            </div>
            <p class="text-slate-500 mb-2">Official Form 23 or Nomination Certificate issued by IEBC (or verify original at desk).</p>
            <input type="file" @change="handleIebcCertChange" accept=".pdf,image/png,image/jpeg" class="w-full max-w-full cursor-pointer text-xs text-slate-600 file:mr-2 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:font-semibold file:text-white hover:file:bg-slate-900" />
          </div>

          <!-- NOTICE Box -->
          <div class="p-4 rounded-xl bg-amber-50/90 border-2 border-amber-300 text-amber-950 shadow-sm">
            <div class="flex items-center space-x-2 font-black text-xs uppercase tracking-wider text-amber-900">
              <AlertCircle class="w-4 h-4 text-amber-700 flex-shrink-0" />
              <span>NOTICE</span>
            </div>
            <p class="mt-1 text-xs font-semibold text-amber-900 leading-relaxed">
              (Physical verification of documents is mandatory to ensure full onboarding)
            </p>
            <p class="mt-0.5 text-[11px] text-amber-800">
              Kindly present your original National Identity Card / Passport and official IEBC Certificate upon reporting to the Clerks (L&P) Registration Desk at Parliament Buildings.
            </p>
          </div>

          <div class="flex flex-col-reverse gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:justify-between">
            <button 
              type="button" 
              @click="currentStep = 2" 
              class="flex w-full items-center justify-center space-x-1.5 rounded-xl border border-slate-200 px-5 py-2.5 font-bold text-slate-700 hover:bg-slate-50 sm:w-auto"
            >
              <ArrowLeft class="w-4 h-4" />
              <span>Back</span>
            </button>
            <button 
              type="button"
              @click="submitOnboarding"
              :disabled="isSubmitting"
              class="flex w-full items-center justify-center space-x-2 rounded-xl bg-parliament-green px-6 py-2.5 text-center font-extrabold text-white shadow-lg transition-all hover:bg-parliament-green-dark disabled:opacity-50 sm:w-auto"
            >
              <RefreshCw v-if="isSubmitting" class="w-4 h-4 animate-spin" />
              <span>{{ isSubmitting ? 'Submitting Details...' : 'Complete & Submit Registration' }}</span>
            </button>
          </div>
        </div>
      </div>

      <!-- STEP 4: Confirmation Slip & Reference Card -->
      <div v-if="currentStep === 4 && submissionResult" class="bg-white rounded-2xl shadow-lg border-2 border-parliament-gold p-6 sm:p-10">
        
        <div class="text-center pb-6 border-b border-slate-200">
          <div class="w-16 h-16 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center mx-auto mb-3">
            <CheckCircle2 class="w-10 h-10" />
          </div>
          <div class="text-[11px] font-bold text-parliament-gold uppercase tracking-widest">Republic of Kenya · The National Assembly</div>
          <h2 class="text-2xl font-black text-slate-900 mt-1">Onboarding Pre-Registration Complete</h2>
          <p class="text-xs text-slate-600 mt-1">A confirmation notice has been dispatched to your email address.</p>
        </div>

        <!-- Official Reference Box -->
        <div class="my-6 p-6 rounded-2xl bg-slate-900 text-white text-center shadow-inner">
          <div class="text-xs uppercase text-parliament-gold font-bold tracking-wider">Your Official MORS Reference Number</div>
          <div class="mt-1 break-all text-2xl font-black tracking-widest text-white sm:text-3xl">{{ submissionResult.reference_number }}</div>
          <div class="text-xs text-slate-400 mt-1">Please quote this reference number upon arrival at Parliament Buildings.</div>
        </div>

        <!-- Details Summary -->
        <div class="space-y-4 text-xs">
          <h3 class="font-bold text-sm text-slate-900 pb-1 border-b border-slate-100">Member Onboarding Summary</h3>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-slate-50 p-4 rounded-xl">
            <div><span class="text-slate-500">Member Name:</span> <strong class="text-slate-900 block">{{ submissionResult.member_name }}</strong></div>
            <div><span class="text-slate-500">Category:</span> <strong class="text-slate-900 block">{{ submissionResult.category.replace('_', ' ') }}</strong></div>
            <div><span class="text-slate-500">National ID:</span> <strong class="text-slate-900 block">{{ formData.national_id }}</strong></div>
            <div><span class="text-slate-500">Official Mobile:</span> <strong class="text-slate-900 block">{{ formData.phone }}</strong></div>
            <div><span class="text-slate-500">Submission Timestamp:</span> <strong class="text-slate-900 block">{{ new Date().toLocaleString() }}</strong></div>
            <div><span class="text-slate-500">Next Step:</span> <strong class="text-parliament-green block">Report to Clerks (L&P) Registration Desk</strong></div>
          </div>

          <!-- Instructions on Arrival -->
          <div class="p-4 rounded-xl border border-slate-200 space-y-2">
            <h4 class="font-bold text-slate-900">Next Steps at Parliament Buildings:</h4>
            <ul class="list-disc list-inside space-y-1 text-slate-600">
              <li>Carry your <strong>ORIGINAL National Identity Card</strong> or valid Passport.</li>
              <li>Carry your <strong>ORIGINAL IEBC Certificate of Election/Nomination</strong>.</li>
              <li>Report to the <strong>Registration Desk (Clerks L&P)</strong> for physical document verification.</li>
              <li>Proceed through <strong>Media Relations</strong> (Photo approval), <strong>ICT</strong> (Chamber biometrics), <strong>Security</strong> (Badge), and <strong>HR & Finance</strong>.</li>
            </ul>
          </div>

          <!-- Secretariat Contact for Corrections -->
          <div class="p-4 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div>
              <div class="font-bold text-slate-800">Need to make a correction?</div>
              <div class="text-slate-500">Contact the Registration Secretariat before check-in:</div>
            </div>
            <div class="text-left text-slate-700 sm:text-right">
              <div class="flex items-center space-x-1.5"><Mail class="w-3.5 h-3.5 text-parliament-green" /> <span>{{ portalStatus.help_desk_email }}</span></div>
              <div class="flex items-center space-x-1.5 mt-0.5"><Phone class="w-3.5 h-3.5 text-parliament-green" /> <span>{{ portalStatus.help_desk_phone }}</span></div>
            </div>
          </div>
        </div>

        <div class="mt-8 flex flex-col sm:flex-row justify-center gap-3 no-print">
          <button 
            @click="printReferenceSlip"
            class="px-6 py-2.5 rounded-xl bg-slate-900 hover:bg-black text-white font-bold flex items-center justify-center space-x-2 shadow-md"
          >
            <Printer class="w-4 h-4 text-parliament-gold" />
            <span>Print Confirmation Slip</span>
          </button>
          <button 
            @click="restartForm"
            class="px-6 py-2.5 rounded-xl border border-slate-200 text-slate-700 font-bold hover:bg-slate-50"
          >
            Onboard Another Member
          </button>
        </div>

      </div>

    </main>

    <!-- Footer -->
    <footer class="bg-white border-t border-slate-200 py-6 mt-12 text-center text-xs text-slate-500 no-print">
      <div class="max-w-4xl mx-auto px-4">
        <p class="font-bold text-slate-700">Office of the Clerk · The National Assembly of Kenya</p>
        <p class="mt-1">Members' Onboarding & Records System (MORS) · 14th Parliament Induction 2027</p>
      </div>
    </footer>

  </div>
</template>
