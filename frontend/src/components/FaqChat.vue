<script setup>
import { ref, computed } from 'vue'
import { MessageCircle, X } from 'lucide-vue-next'

const open = ref(false)
const audience = ref('')
const currentId = ref('')

const questions = {
  member: [
    {
      id: 'find',
      ask: 'How do I find my name?',
      answer: 'Search your surname exactly as it is printed in the IEBC gazette notice. Before the form opens, enter the National ID number on your identity card. It must match the number on your gazetted record. A name on its own is not enough.',
      next: ['email', 'bring']
    },
    {
      id: 'email',
      ask: 'Which email should I use?',
      answer: 'Use a personal email address. Do not enter an official Parliament email. That address is where your reference number is sent.',
      next: ['pa', 'scans']
    },
    {
      id: 'pa',
      ask: 'Who is the personal assistant?',
      answer: 'Enter the full name, phone and email of the person who will liaise with Parliament during onboarding.',
      next: ['scans', 'mistake']
    },
    {
      id: 'scans',
      ask: 'Must I upload scans?',
      answer: 'Scans are optional. Physical verification of the original documents is mandatory at the registration desk.',
      next: ['bring', 'where']
    },
    {
      id: 'bring',
      ask: 'What do I bring to Parliament?',
      answer: 'Bring your original national identity card or passport, and the original IEBC certificate of election or nomination. Quote your MORS reference number.',
      next: ['where', 'mistake']
    },
    {
      id: 'where',
      ask: 'Where do I report?',
      answer: 'Report to the Clerks (Legal & Parliamentary) registration desk at Parliament Buildings. After that you go through Media, ICT, Security, and HR & Finance.',
      next: ['bring', 'find']
    },
    {
      id: 'mistake',
      ask: 'I entered the wrong details.',
      answer: 'Contact the registration secretariat before you are checked in. At the desk, the clerk can open your particulars and correct them against the physical documents.',
      next: ['where', 'email']
    }
  ],
  staff: [
    {
      id: 'dept',
      ask: 'What does my department clear?',
      answer: 'Clerks confirm physical documents and biodata. Media approves the photograph. ICT captures chamber biometrics. Security issues the badge. HR & Finance records the bank, NSSF and SHA details. You only work your own department.',
      next: ['print', 'biodata']
    },
    {
      id: 'print',
      ask: 'How do I print my unit list?',
      answer: 'Open Reports. Your department list is the first tab. It shows how many members you have cleared and how many are still waiting, then the names and the details your unit records. Use Print.',
      next: ['dept', 'gazette']
    },
    {
      id: 'biodata',
      ask: 'Who can print the full biodata roll?',
      answer: 'The Office of the Clerk and HR & Finance can print the full biodata of members who have been onboarded, including bank details.',
      next: ['print', 'gazette']
    },
    {
      id: 'gazette',
      ask: 'Who can clear the gazette list?',
      answer: 'Only the system administrator can withdraw the gazette and clear the whole member register. The confirmation phrase is WITHDRAW GAZETTE.',
      next: ['print', 'dept']
    }
  ]
}

const starters = computed(() => (audience.value ? questions[audience.value].slice(0, 4) : []))
const current = computed(() => {
  if (!audience.value || !currentId.value) return null
  return questions[audience.value].find((item) => item.id === currentId.value) || null
})
const followUps = computed(() => {
  if (!current.value) return []
  return current.value.next
    .map((id) => questions[audience.value].find((item) => item.id === id))
    .filter(Boolean)
})

const chooseAudience = (value) => {
  audience.value = value
  currentId.value = ''
}
const reset = () => {
  audience.value = ''
  currentId.value = ''
}
</script>

<template>
  <div class="no-print">
    <button
      v-if="!open"
      type="button"
      class="fixed bottom-4 right-4 z-40 flex items-center gap-2 rounded-full bg-parliament-green px-4 py-3 text-sm font-semibold text-white shadow-lg"
      @click="open = true"
    >
      <MessageCircle class="h-4 w-4" />
      <span>Ask MORS</span>
    </button>

    <section
      v-else
      class="fixed bottom-4 right-4 z-40 flex max-h-[70vh] w-[min(22rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
    >
      <header class="flex items-center justify-between bg-[#0c3d24] px-4 py-3 text-white">
        <div>
          <div class="text-[10px] font-semibold uppercase tracking-[0.16em] text-parliament-gold">Guide</div>
          <div class="font-serif text-lg leading-none">Ask MORS</div>
        </div>
        <button type="button" class="rounded-lg p-1 hover:bg-white/10" aria-label="Close guide" @click="open = false">
          <X class="h-4 w-4" />
        </button>
      </header>

      <div class="space-y-3 overflow-y-auto px-4 py-4 text-sm">
        <p class="text-slate-600">Choose a question. This guide does not take free-typed questions.</p>

        <div v-if="!audience" class="grid gap-2">
          <button type="button" class="rounded-xl border border-slate-200 px-3 py-2 text-left font-semibold text-slate-800 hover:bg-slate-50" @click="chooseAudience('member')">
            I am a Member
          </button>
          <button type="button" class="rounded-xl border border-slate-200 px-3 py-2 text-left font-semibold text-slate-800 hover:bg-slate-50" @click="chooseAudience('staff')">
            I am Parliament staff
          </button>
        </div>

        <template v-else>
          <button type="button" class="text-xs font-semibold text-parliament-green" @click="reset">Choose a different person</button>

          <div v-if="current" class="rounded-xl bg-[#f4f6f2] p-3 text-slate-800">
            <div class="text-xs font-bold uppercase tracking-wide text-parliament-gold-dark">{{ current.ask }}</div>
            <p class="mt-1 leading-relaxed">{{ current.answer }}</p>
          </div>

          <div class="text-[11px] font-bold uppercase tracking-wide text-slate-400">{{ current ? 'Related questions' : 'Common questions' }}</div>
          <div class="flex flex-col gap-2">
            <button
              v-for="item in (current ? followUps : starters)"
              :key="item.id"
              type="button"
              class="rounded-xl border border-slate-200 px-3 py-2 text-left text-slate-800 hover:bg-emerald-50"
              @click="currentId = item.id"
            >
              {{ item.ask }}
            </button>
          </div>
        </template>
      </div>
    </section>
  </div>
</template>
