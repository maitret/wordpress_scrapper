<template>
  <div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1rem">
      <h2>Job {{ jobId }}</h2>
      <router-link to="/" class="btn btn-primary btn-sm">← Volver</router-link>
    </div>

    <div v-if="loading" class="card" style="text-align:center;padding:2rem">Cargando…</div>

    <template v-else-if="job">
      <!-- Status -->
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <div>
            <span :class="'badge badge-' + job.status">{{ job.status }}</span>
            <span style="margin-left:0.75rem;color:var(--text-muted);font-size:0.85rem">
              {{ job.config?.url }}
            </span>
          </div>
          <div style="display:flex;gap:0.5rem">
            <a
              v-if="job.status === 'completed'"
              :href="downloadUrl"
              class="btn btn-primary btn-sm"
              target="_blank"
            >
              Descargar ZIP
            </a>
            <button class="btn btn-danger btn-sm" @click="remove">Eliminar</button>
          </div>
        </div>

        <!-- Progress bar -->
        <div v-if="job.status === 'running' && job.progress" style="margin-top:1rem">
          <div class="progress-bar">
            <div class="progress-bar-fill" :style="{ width: progressPct + '%' }"></div>
          </div>
          <p style="font-size:0.85rem;color:var(--text-muted);margin-top:0.25rem">
            {{ job.progress.message || 'Procesando…' }}
          </p>
        </div>
      </div>

      <!-- Stats -->
      <div v-if="job.stats" class="stats-grid">
        <div class="stat-card">
          <div class="value">{{ job.stats.pages_downloaded }}</div>
          <div class="label">Páginas</div>
        </div>
        <div class="stat-card">
          <div class="value">{{ job.stats.resources_downloaded }}</div>
          <div class="label">Recursos</div>
        </div>
        <div class="stat-card">
          <div class="value">{{ job.stats.errors }}</div>
          <div class="label">Errores</div>
        </div>
        <div class="stat-card">
          <div class="value">{{ formatSize(job.stats.total_bytes) }}</div>
          <div class="label">Tamaño total</div>
        </div>
        <div class="stat-card">
          <div class="value">{{ job.stats.elapsed_seconds?.toFixed(1) }}s</div>
          <div class="label">Tiempo</div>
        </div>
        <div class="stat-card">
          <div class="value">{{ job.stats.resources_skipped }}</div>
          <div class="label">Omitidos</div>
        </div>
      </div>

      <!-- Error -->
      <div v-if="job.error" class="card" style="border-color:var(--danger)">
        <strong style="color:var(--danger)">Error:</strong>
        <pre style="margin-top:0.5rem;white-space:pre-wrap;font-size:0.85rem">{{ job.error }}</pre>
      </div>

      <!-- Config summary -->
      <details class="card" style="cursor:pointer">
        <summary style="font-weight:600">Configuración</summary>
        <pre style="margin-top:0.75rem;font-size:0.8rem;overflow-x:auto">{{ JSON.stringify(job.config, null, 2) }}</pre>
      </details>
    </template>

    <div v-else class="card" style="text-align:center;padding:2rem">
      Job no encontrado.
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getJobStatus, deleteJob, getDownloadUrl } from '../api'

const route = useRoute()
const router = useRouter()

const jobId = route.params.id
const job = ref(null)
const loading = ref(true)
let pollTimer = null

const downloadUrl = computed(() => getDownloadUrl(jobId))

const progressPct = computed(() => {
  const p = job.value?.progress
  if (!p) return 0
  if (p.total_pages && p.status === 'crawling') {
    return Math.round((p.current_page / p.total_pages) * 50)
  }
  if (p.total_resources && p.status === 'downloading') {
    return 50 + Math.round((p.current_resource / p.total_resources) * 50)
  }
  return 0
})

async function load() {
  try {
    const { data } = await getJobStatus(jobId)
    job.value = data

    // Stop polling if terminal state
    if (['completed', 'failed'].includes(data.status)) {
      stopPolling()
    }
  } catch (e) {
    console.error(e)
    stopPolling()
  } finally {
    loading.value = false
  }
}

function startPolling() {
  pollTimer = setInterval(load, 2000)
}

function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

async function remove() {
  if (!confirm('¿Eliminar este job y sus archivos?')) return
  try {
    await deleteJob(jobId)
    router.push('/')
  } catch (e) {
    alert('Error: ' + e.message)
  }
}

function formatSize(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

onMounted(() => {
  load()
  startPolling()
})

onBeforeUnmount(stopPolling)
</script>
