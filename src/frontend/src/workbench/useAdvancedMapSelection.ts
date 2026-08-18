import { useEffect, useRef, useState } from "react";
import { updateExploreUrl } from "./exploreUrl";

export function useAdvancedMapSelection(
  routeIds: string[],
  itemIds: string[],
  activityLabels: string[],
) {
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [selectedStatisticActivity, setSelectedStatisticActivity] = useState<string | null>(null);
  const [hoveredItemId, setHoveredItemId] = useState<string | null>(null);
  const [focusedItemId, setFocusedItemId] = useState<string | null>(null);
  const selectedRouteButtonRef = useRef<HTMLButtonElement | null>(null);
  const selectedItemButtonRef = useRef<HTMLButtonElement | null>(null);
  const selectedStatisticButtonRef = useRef<HTMLButtonElement | null>(null);
  const routeKey = routeIds.join("|");
  const itemKey = itemIds.join("|");
  const activityKey = activityLabels.join("|");

  function clearRoute(restoreFocus = false, updateHistory = true) {
    setSelectedRouteId(null);
    if (updateHistory) updateExploreUrl((params) => params.delete("route"));
    if (restoreFocus) {
      requestAnimationFrame(() => selectedRouteButtonRef.current?.isConnected && selectedRouteButtonRef.current.focus());
    }
  }

  function clearItem(restoreFocus = false, updateHistory = true) {
    setSelectedItemId(null);
    if (updateHistory) updateExploreUrl((params) => params.delete("map_item"));
    if (restoreFocus) {
      requestAnimationFrame(() => selectedItemButtonRef.current?.isConnected && selectedItemButtonRef.current.focus());
    }
  }

  function clearStatistic(restoreFocus = false, updateHistory = true) {
    setSelectedStatisticActivity(null);
    if (updateHistory) updateExploreUrl((params) => params.delete("map_activity"));
    if (restoreFocus) {
      requestAnimationFrame(() => selectedStatisticButtonRef.current?.isConnected && selectedStatisticButtonRef.current.focus());
    }
  }

  function selectStatistic(activity: string, trigger: HTMLButtonElement) {
    selectedStatisticButtonRef.current = trigger;
    const nextActivity = selectedStatisticActivity === activity ? null : activity;
    setSelectedStatisticActivity(nextActivity);
    setSelectedRouteId(null);
    updateExploreUrl((params) => {
      if (nextActivity) params.set("map_activity", nextActivity);
      else params.delete("map_activity");
      params.delete("route");
      params.delete("map_item");
    });
  }

  function selectItem(itemId: string, trigger: HTMLButtonElement) {
    selectedItemButtonRef.current = trigger;
    const nextItemId = selectedItemId === itemId ? null : itemId;
    setSelectedItemId(nextItemId);
    setSelectedRouteId(null);
    setSelectedStatisticActivity(null);
    updateExploreUrl((params) => {
      if (nextItemId) params.set("map_item", nextItemId);
      else params.delete("map_item");
      params.delete("route");
      params.delete("map_activity");
    });
  }

  function selectRoute(routeId: string, trigger: HTMLButtonElement) {
    selectedRouteButtonRef.current = trigger;
    const nextRoute = selectedRouteId === routeId ? null : routeId;
    setSelectedRouteId(nextRoute);
    setSelectedItemId(null);
    setSelectedStatisticActivity(null);
    updateExploreUrl((params) => {
      if (nextRoute) params.set("route", nextRoute);
      else params.delete("route");
      params.delete("map_activity");
      params.delete("map_item");
    });
  }

  function chooseActivity(activity: string) {
    setSelectedStatisticActivity(activity);
    setSelectedRouteId(null);
    setSelectedItemId(null);
    updateExploreUrl((params) => {
      params.set("map_activity", activity);
      params.set("reel", "routes");
      params.delete("route");
      params.delete("map_item");
    });
  }

  useEffect(() => {
    if (selectedRouteId && routeIds.length && !routeIds.includes(selectedRouteId)) {
      setSelectedRouteId(null);
      updateExploreUrl((params) => params.delete("route"), "replace");
    }
  }, [selectedRouteId, routeKey]);

  useEffect(() => {
    if (selectedItemId && itemIds.length && !itemIds.includes(selectedItemId)) {
      setSelectedItemId(null);
      updateExploreUrl((params) => params.delete("map_item"), "replace");
    }
  }, [selectedItemId, itemKey]);

  useEffect(() => {
    if (selectedStatisticActivity && activityLabels.length && !activityLabels.includes(selectedStatisticActivity)) {
      setSelectedStatisticActivity(null);
      updateExploreUrl((params) => params.delete("map_activity"), "replace");
    }
  }, [selectedStatisticActivity, activityKey]);

  return {
    selectedRouteId,
    setSelectedRouteId,
    selectedItemId,
    setSelectedItemId,
    selectedStatisticActivity,
    setSelectedStatisticActivity,
    hoveredItemId,
    setHoveredItemId,
    focusedItemId,
    setFocusedItemId,
    clearRoute,
    clearItem,
    clearStatistic,
    selectStatistic,
    selectItem,
    selectRoute,
    chooseActivity,
  };
}
