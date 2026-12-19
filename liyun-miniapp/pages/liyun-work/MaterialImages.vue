<template>
  <view class="evidence">
    <view class="material-bar">
      <text>{{ title }}</text
      ><text v-if="editable" class="material-count">{{ entries.length }} / {{ limit }}</text>
    </view>
    <view class="pictures">
      <view v-for="(item, i) in entries" :key="item.src || item.id" class="material">
        <image
          v-if="source(item)"
          class="evidence-image"
          :src="source(item)"
          mode="aspectFit"
          @tap="enlarge(item)"
          @error="broken(item)"
        />
        <text v-else class="read-state" @tap="load(item)">{{ failure[item.id] || '读取中…' }}</text>
        <text v-if="editable && !disabled" class="remove-material" @tap.stop="remove(i)">移除</text>
      </view>
      <button
        v-if="editable && entries.length < limit"
        :disabled="disabled || choosing"
        class="add-picture"
        @tap="choose"
      >
        <uni-icons type="camera" size="23" color="#08786d" /><text>{{
          buttonText || (limit === 1 ? '拍照回单' : '添加图片')
        }}</text>
      </button>
    </view>
    <text v-if="editable" class="evidence-hint">{{
      local
        ? '模拟图片仅本次打开可看，请使用测试素材。'
        : hint || '选填，可拍照或从相册添加。每张不超过 5 MB。'
    }}</text>
  </view>
</template>
<script setup>
  import { computed, ref, watch, onBeforeUnmount } from 'vue';
  import { toast, preview } from './work.js';
  import { choosePictures, downloadPicture, releaseImage } from './materials.js';
  const props = defineProps({
    title: { type: String, default: '申请凭证' },
    limit: { type: Number, default: 3 },
    buttonText: String,
    hint: String,
    editable: Boolean,
    disabled: Boolean,
    modelValue: { type: Array, default: () => [] },
    ids: { type: Array, default: () => [] },
  });
  const emit = defineEmits(['update:modelValue']);
  const local = preview();
  const choosing = ref(false);
  const result = ref({}),
    failure = ref({});
  const pending = new Set();
  let live = true;
  const entries = computed(() =>
    props.editable ? props.modelValue : props.ids.map((id) => ({ id })),
  );
  const source = (item) => item.src || result.value[item.id];
  async function load(item) {
    const id = item.id;
    if (!id || pending.has(id) || source(item)) return;
    pending.add(id);
    failure.value[id] = '';
    try {
      const image = await downloadPicture(id);
      if (live && entries.value.some((x) => x.id === id)) result.value[id] = image;
      else if (!local) releaseImage(image);
    } catch (error) {
      if (live) failure.value[id] = error.message;
    } finally {
      pending.delete(id);
    }
  }
  watch(
    () => entries.value.map((x) => x.id),
    () => {
      for (const [id, src] of Object.entries(result.value)) {
        if (!entries.value.some((x) => x.id === id)) {
          if (!local) releaseImage(src);
          delete result.value[id];
        }
      }
      for (const item of entries.value) if (item.id && !item.src) load(item);
    },
    { immediate: true },
  );
  onBeforeUnmount(() => {
    live = false;
    if (!local) Object.values(result.value).forEach(releaseImage);
  });
  function broken(item) {
    if (item.src) return toast('无法读取图片，请移除后重选');
    if (!local) releaseImage(result.value[item.id]);
    delete result.value[item.id];
    failure.value[item.id] = '加载失败，点此重试';
  }
  function enlarge(item) {
    const urls = entries.value.map(source).filter(Boolean);
    if (urls.length) uni.previewImage({ current: source(item), urls });
  }
  function remove(i) {
    if (props.disabled) return;
    emit(
      'update:modelValue',
      entries.value.filter((_, idx) => idx !== i),
    );
  }
  async function choose() {
    if (choosing.value || props.disabled) return;
    choosing.value = true;
    try {
      const list = await choosePictures(props.limit - entries.value.length);
      if (live && list.length && !props.disabled)
        emit('update:modelValue', [...entries.value, ...list]);
    } catch (error) {
      toast(error.message);
    } finally {
      choosing.value = false;
    }
  }
</script>
<style scoped>
  .evidence {
    margin-top: 25rpx;
  }
  .material-bar,
  .pictures {
    display: flex;
    align-items: center;
    gap: 14rpx;
  }
  .material-bar {
    justify-content: space-between;
    font-size: 27rpx;
    font-weight: 600;
  }
  .material-count,
  .evidence-hint {
    font-weight: 400;
    color: #637c74;
    font-size: 23rpx;
  }
  .evidence-hint {
    display: block;
    margin-top: 11rpx;
    line-height: 1.55;
  }
  .pictures {
    margin-top: 14rpx;
    flex-wrap: wrap;
  }
  .material,
  .add-picture {
    width: 168rpx;
    height: 152rpx;
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #f2f8f5;
    border: 1px solid #cfe4db;
    overflow: hidden;
    border-radius: 17rpx;
    box-sizing: border-box;
  }
  .evidence-image {
    height: 100%;
    width: 100%;
  }
  .add-picture {
    padding: 0;
    margin: 0;
    border: 1px dashed #70b4a3;
    color: #08786d;
    line-height: 1.5;
    flex-direction: column;
    gap: 4rpx;
    font-weight: 600;
    font-size: 24rpx;
  }
  .add-picture::after {
    border: none;
  }
  .remove-material {
    position: absolute;
    right: 0;
    top: 0;
    font-size: 22rpx;
    color: white;
    padding: 7rpx 11rpx;
    background: #143731cc;
    border-radius: 0 0 0 12rpx;
  }
  .read-state {
    font-size: 22rpx;
    color: #526e67;
    text-align: center;
    padding: 11rpx;
  }
</style>
