<script setup lang="ts">
import { GootipEmailLayout } from '../../components/layout/gootip-email-layout.vue';

const props = defineProps<{
  otp: string;
}>();

definePreviewProps<{ otp: string }>({
  otp: '012345',
});
</script>

<template>
  <GootipEmailLayout preheader="Your Gootip sign-in code">
    <Heading level="1" class="m-0 text-center text-2xl font-semibold text-stone-900">
      Your sign-in code
    </Heading>
    <Text class="mt-5 text-center text-base text-stone-700">
      Enter this code to finish signing in to Gootip.
    </Text>
    <Section class="my-8 rounded-xl bg-stone-100 px-5 py-6">
      <Text class="m-0 text-center font-mono text-3xl font-semibold tracking-[0.3em] text-stone-900">
        <Raw>{{ props.otp }}</Raw>
      </Text>
    </Section>
    <Text class="m-0 text-center text-sm text-stone-600">
      This code expires in five minutes. If you did not request it, you can ignore this email.
    </Text>
  </GootipEmailLayout>
</template>
