<template>
  <div class="grid min-h-full place-items-center bg-ui-bg p-4">
    <div class="card w-full max-w-sm p-7">
      <div class="mb-5 text-center">
        <div class="mx-auto mb-2 grid h-11 w-11 place-items-center rounded-xl bg-ui-primary text-white">
          <svg width="22" height="22" viewBox="0 0 20 20" fill="none"><rect x="3" y="2" width="14" height="16" rx="2" stroke="white" stroke-width="1.5"/><path d="M6 7h8M6 10h8M6 13h5" stroke="white" stroke-width="1.2"/></svg>
        </div>
        <h1 class="text-lg font-bold">DocEditor</h1>
      </div>
      <slot />
    </div>
  </div>
</template>
