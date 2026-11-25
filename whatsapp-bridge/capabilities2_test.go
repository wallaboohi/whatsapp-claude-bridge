package main

import "testing"

func TestBuildMediaKinds(t *testing.T) {
	m, desc, handled, err := buildMedia(nil, "live_location", specialPayload{Lat: 32.3, Lng: 35.5, Text: "בדרך"})
	if !handled || err != nil || m.GetLiveLocationMessage() == nil || desc == "" {
		t.Fatalf("live_location: %v %v %q", handled, err, desc)
	}
	if _, _, h, err := buildMedia(nil, "live_location", specialPayload{}); !h || err == nil {
		t.Fatal("live_location without coordinates must fail")
	}
	if _, _, h, err := buildMedia(nil, "sticker", specialPayload{}); !h || err == nil {
		t.Fatal("sticker without file must fail")
	}
	if _, _, h, err := buildMedia(nil, "album", specialPayload{Files: []string{"a.jpg"}}); !h || err == nil {
		t.Fatal("album with one image must fail")
	}
	if m, _, h, err := buildMedia(nil, "album", specialPayload{Files: []string{"a.jpg", "b.jpg"}}); !h || err != nil || m.GetAlbumMessage().GetExpectedImageCount() != 2 {
		t.Fatal("album parent not built")
	}
	if _, _, h, _ := buildMedia(nil, "poll", specialPayload{}); h {
		t.Fatal("other kinds must fall through")
	}
}
