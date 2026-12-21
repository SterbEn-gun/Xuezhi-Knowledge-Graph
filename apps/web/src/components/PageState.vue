<script setup lang="ts">
defineProps<{ loading?: boolean; error?: string; empty?: boolean }>();
defineEmits<{ retry: [] }>();
</script>
<template>
  <div v-if="loading" class="state" role="status">
    <el-skeleton :rows="5" animated />
  </div>
  <div v-else-if="error" class="state" role="alert">
    <h3>暂时没能加载</h3>
    <p>{{ error }}</p>
    <el-button @click="$emit('retry')">重新加载</el-button>
  </div>
  <el-empty
    v-else-if="empty"
    description="这里还是空的，先添加课程或资料吧。"
  /><slot v-else />
</template>
