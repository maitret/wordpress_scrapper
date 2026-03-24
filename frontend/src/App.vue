<template>
  <div>
    <header class="navbar">
      <div class="container">
        <h1>🕸️ WP Scrapper</h1>
        <nav>
          <router-link to="/">Dashboard</router-link>
          <router-link to="/new">Nuevo Scrape</router-link>
        </nav>
      </div>
    </header>
    <main class="container">
      <router-view />
    </main>
  </div>
</template>
