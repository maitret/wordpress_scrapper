<template>
  <div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1rem">
      <h2>Jobs</h2>
      <router-link to="/new" class="btn btn-primary">+ Nuevo Scrape</router-link>
    </div>

    <div v-if="loading" class="card" style="text-align:center;padding:2rem">
      Cargando…
    </div>

    <div v-else-if="jobs.length === 0" class="card" style="text-align:center;padding:2rem">
      No hay jobs aún. <router-link to="/new">Inicia uno.</router-link>
    </div>

    <table v-else>
      <thead>
        <tr>
          <th>ID</th>
          <th>URL</th>
          <th>Estado</th>
          <th>Creado</th>
          <th>Acciones</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="job in jobs" :key="job.id">
          <td>
            <router-link :to="`/job/${job.id}`">{{ job.id }}</router-link>
          </td>
          <td style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
            {{ job.config?.url || '—' }}
          </td>
          <td>
            <span :class="'badge badge-' + job.status">{{ job.status }}</span>
          </td>
          <td>{{ formatDate(job.created_at) }}</td>
          <td>
            <button class="btn btn-danger btn-sm" @click="remove(job.id)">Eliminar</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { listJobs, deleteJob } from '../api'

const jobs = ref([])
const loading = ref(true)

async function load() {
  loading.value = true
  try {
    const { data } = await listJobs()
    jobs.value = data
  } catch (e) {
    console.error('Error loading jobs', e)
  } finally {
    loading.value = false
  }
}

async function remove(id) {
  if (!confirm('¿Eliminar este job y sus archivos?')) return
  try {
    await deleteJob(id)
    jobs.value = jobs.value.filter(j => j.id !== id)
  } catch (e) {
    alert('Error al eliminar: ' + e.message)
  }
}

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

onMounted(load)
</script>
